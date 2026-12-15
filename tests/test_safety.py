import importlib.machinery, importlib.util, json, multiprocessing, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
loader=importlib.machinery.SourceFileLoader('flow',str(Path(__file__).resolve().parents[1]/'flow-batch'))
spec=importlib.util.spec_from_loader(loader.name,loader)
f=importlib.util.module_from_spec(spec);loader.exec_module(f)

def lock_child(directory,queue):
    f.STATE=Path(directory)
    try:
        with f.lock(): queue.put('acquired')
    except f.Stop: queue.put('busy')


_MEDIA=tempfile.TemporaryDirectory()
def sample_media(name,w,h,video=True):
    """测试时用 ffmpeg 现场生成小样片，仓库里不放真实作品。"""
    import subprocess
    out=Path(_MEDIA.name)/name
    if not out.exists():
        if video: cmd=['ffmpeg','-v','error','-f','lavfi','-i',f'color=c=gray:s={w}x{h}:r=10:d=4','-f','lavfi','-i','sine=d=4','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac','-shortest',str(out)]
        else: cmd=['ffmpeg','-v','error','-f','lavfi','-i',f'color=c=gray:s={w}x{h}','-frames:v','1',str(out)]
        subprocess.run(cmd,check=True)
    return out

class Safety(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.old=f.STATE;f.STATE=Path(self.temp.name)
    def tearDown(self): f.STATE=self.old;self.temp.cleanup()
    def test_process_exclusion(self):
        try: ctx=multiprocessing.get_context('fork')
        except ValueError: self.skipTest('Windows 无 fork：由 test_lock_is_exclusive_same_process 覆盖互斥')
        q=ctx.Queue()
        with f.lock():
            p=ctx.Process(target=lock_child,args=(str(f.STATE),q));p.start();p.join(5)
            self.assertEqual(q.get(timeout=1),'busy')
        with f.lock(): pass
    def test_lock_is_exclusive_same_process(self):
        # 同一进程里再取一次锁必须被拒（第二个文件句柄），Windows 的 msvcrt / POSIX 的 flock 都应如此
        with f.lock():
            with self.assertRaises(f.Stop):
                with f.lock(): pass
    def test_unknown_submission_blocks_next_job(self):
        f.put({'id':'old','created':1,'status':'uncertain'})
        f.put({'id':'next','created':2,'status':'queued'})
        with patch.object(f,'call',side_effect=AssertionError('must not call browser')):
            with self.assertRaises(f.Stop): f.work(1)
        self.assertEqual(f.get('next')['status'],'queued')
    def test_unresolved_bypass_requires_recent_reconciliation(self):
        f.put({'id':'old','created':1,'status':'uncertain','kind':'video','prompt':'old prompt'})
        f.put({'id':'new','created':2,'status':'queued','kind':'video','prompt':'new prompt'})
        with patch.object(f,'call',side_effect=AssertionError('browser must not run')):
            with self.assertRaisesRegex(f.Stop,'最近 5 分钟对账'):
                f.work(1,'new',True)
        self.assertEqual(f.get('new')['status'],'queued')
    def test_reconcile_no_asset_preserves_uncertainty(self):
        j={'id':'old','created':1,'status':'uncertain','kind':'video','tab':1,'prompt':'old prompt',
           'quote':{'project':'p','account':'a','selected':['x1']},'baseline':['old-asset']}
        f.put(j)
        with patch.object(f,'tabcheck',return_value=('p','a')),patch.object(f,'query',return_value=[]),patch.object(f,'project_video_assets',return_value=[{'asset':'new-foreign','origin':'generation','prompt':'other prompt'}]):
            result=f.reconcile(j)
        self.assertEqual(result['status'],'uncertain')
        self.assertIn('无与原提示词匹配',result['reconciliation'])
        self.assertGreater(result['reconciled_at'],0)
    def test_error_document_never_video(self):
        p=f.STATE/'fake.mp4';p.write_text('<?xml version="1.0"?><Error><Code>AccessDenied</Code></Error>')
        with self.assertRaisesRegex(f.Stop,'AccessDenied'): f.verify(p)
    def test_signed_url_json_escaping(self):
        url='https://flow-content.google/video/11111111-1111-1111-1111-111111111111?Expires=1&Signature=example'
        nested=json.dumps([url]).replace('&','\\u0026')
        text=json.dumps([['wrb.fr','as29s',nested]],separators=(',',':'))
        with patch.object(f,'call',return_value=text): self.assertEqual(f.network_video(1)[0]['url'],url)
    def test_account_change_never_retries_submission(self):
        j={'id':'original','created':1,'status':'submitted','tab':1,'quote':{'project':'p','account':'first'},'baseline':[]}
        with patch.object(f,'tabcheck',return_value=('p','second')):
            with patch.object(f,'click',side_effect=AssertionError('must not submit')):
                with self.assertRaisesRegex(f.Stop,'账号已改变'): f.watch(j,1)
    def test_silent_download_never_clicks_native_download(self):
        import shutil,time
        asset='11111111-1111-1111-1111-111111111111'
        url='https://flow-content.google/video/'+asset+'?Expires='+str(int(time.time()+3600))
        response=json.dumps([['wrb.fr','as29s',json.dumps([url])]],separators=(',',':'))
        sample=sample_media('cat-720.mp4',1280,720)
        def fetch(tab,url,temp,kind='video'): shutil.copyfile(sample,temp); return {'status':200}
        with patch.object(f,'open_asset'), patch.object(f,'snapshot',return_value='# Flow — https://flow.google.com/project/p'), patch.object(f,'call',return_value=response), patch.object(f,'fetch_media',side_effect=fetch), patch.object(f,'click',side_effect=AssertionError('native download forbidden')):
            result=f.download(1,asset,f.STATE/'silent.mp4','720')
            self.assertEqual(result['status'],'complete')
            self.assertEqual(result['bytes'],sample.stat().st_size)
    def test_missing_rendition_stops_without_native_download(self):
        # 720p 没有现成地址：停下，不点下载菜单
        with patch.object(f,'open_asset'), patch.object(f,'snapshot',return_value='# Flow — https://flow.google.com/project/p'), patch.object(f,'has',return_value=False), patch.object(f,'call',side_effect=f.Stop('NO_MATCH')), patch.object(f,'click',side_effect=AssertionError('native download forbidden')):
            with self.assertRaisesRegex(f.Stop,'不点网页下载菜单'):
                f.download('p1','11111111-1111-1111-1111-111111111111',f.STATE/'missing.mp4','720')
    def test_1080_uses_ego_download_listener(self):
        # 1080p 没有现成地址：走 Ego 接住的下载菜单；分辨率不是 1080 不交付
        seen=[]
        def call(cmd,tab=None,**kw):
            seen.append(cmd)
            if cmd=='menu-download': Path(kw['path']).write_bytes(b'x'); return json.dumps({'ok':True,'status':200})
            raise f.Stop('NO_MATCH')
        info={'streams':[{'codec_type':'video','width':1280,'height':720}],'format':{'duration':'4'}}
        with patch.object(f,'open_asset'), patch.object(f,'snapshot',return_value='# Flow — https://flow.google.com/project/p'), patch.object(f,'call',side_effect=call), patch.object(f,'verify',return_value=info), patch.object(f,'click',side_effect=AssertionError('no direct click')):
            with self.assertRaisesRegex(f.Stop,'分辨率与请求不符'):
                f.download('p1','11111111-1111-1111-1111-111111111111',f.STATE/'hd.mp4','1080')
        self.assertIn('menu-download',seen)
        for x in f.STATE.glob('hd.mp4*'): x.unlink()
    def test_playback_request_can_supply_silent_video_url(self):
        import shutil,time
        asset='11111111-1111-1111-1111-111111111111'
        url='https://flow-content.google/video/'+asset+'?Expires='+str(int(time.time()+3600))
        sample=sample_media('cat-720.mp4',1280,720)
        def fetch(tab,candidate,temp,kind='video'):
            self.assertEqual(candidate,url);shutil.copyfile(sample,temp);return {'status':200}
        with patch.object(f,'open_asset'),patch.object(f,'snapshot',return_value='# Flow — https://flow.google.com/project/p'),patch.object(f,'call',side_effect=f.Stop('NO_MATCH')),patch.object(f,'observed_media_urls',return_value=[url]),patch.object(f,'fetch_media',side_effect=fetch),patch.object(f,'click',side_effect=AssertionError('native download forbidden')):
            result=f.download(1,asset,f.STATE/'preview.mp4','720')
        self.assertEqual(result['status'],'complete')
    def test_http_error_fetch_never_delivers(self):
        # Ego 桥报 403 时只停下，不当成视频
        with patch.object(f,'call',return_value=json.dumps({'ok':False,'status':403,'reason':'media_http_error'})):
            with self.assertRaisesRegex(f.Stop,'403'): f.fetch_media('p1','https://example.invalid/video',f.STATE/'x.mp4')
    def test_ego_bridge_result_parsing(self):
        import subprocess
        ok=subprocess.CompletedProcess([],0,'', 'noise\nHFRESULT '+json.dumps({'ok':True,'out':'[]'})+'\n')
        bad=subprocess.CompletedProcess([],0,'HFRESULT '+json.dumps({'ok':False,'error':'NO_MATCH'}),'')
        none=subprocess.CompletedProcess([],1,'','boom')
        with patch.object(f.subprocess,'run',return_value=ok): self.assertEqual(f.call('query','p1',selector='x'),'[]')
        with patch.object(f.subprocess,'run',return_value=bad):
            with self.assertRaisesRegex(f.Stop,'NO_MATCH'): f.call('network','p1',body='rpcids=as29s')
        with patch.object(f.subprocess,'run',return_value=none):
            with self.assertRaises(f.Stop): f.call('snapshot','p1')
    def test_tab_must_be_ego_label(self):
        import argparse
        self.assertEqual(f.tab_arg('p2'),'p2')
        with self.assertRaises(argparse.ArgumentTypeError): f.tab_arg('1')
    def test_existing_matching_prompt_is_not_appended(self):
        q={'fingerprint':'approved','selected':['videocam 视频','x1']}
        j={'id':'prefilled','created':1,'status':'queued','tab':1,'prompt':'already filled','quote':q,'kind':'video'}
        f.put(j)
        def query(tab,selector,*args):
            return ['already filled'] if selector.startswith('[contenteditable') else []
        with patch.object(f,'restore_approved',return_value=q),patch.object(f,'close_settings'),patch.object(f,'query',side_effect=query),patch.object(f,'project_all_asset_ids',return_value=[]),patch.object(f,'click') as click,patch.object(f,'call',side_effect=AssertionError('must not append matching text')),patch.object(f,'watch',side_effect=lambda job,timeout:job):
            result=f.work(1)
            self.assertEqual(result['status'],'submitted')
            self.assertTrue(result['submit_attempted'])
            click.assert_called_once_with(1,'开始生成')
    def test_restore_rejects_price_change_before_submission(self):
        q={'project':'p','account':'a','model':'m','selected':['x1'],'fingerprint':'approved'}
        changed={**q,'fingerprint':'more-expensive'}
        with patch.object(f,'quote',side_effect=[q,changed]),patch.object(f,'query',return_value=[{'text':'x1','checked':'true'}]),patch.object(f,'click',side_effect=AssertionError('must not submit')):
            with self.assertRaisesRegex(f.Stop,'费用或配置不符'): f.restore_approved(1,q)
    def test_navigation_receipt_before_query_json(self):
        with patch.object(f,'call',return_value='页面地址已改变，请核对当前项目\n[\n "correct prompt"\n]\n'):
            self.assertEqual(f.query(1,'selector'),['correct prompt'])
        with patch.object(f,'call',return_value='invalid [truncated'):
            with self.assertRaises(f.Stop): f.query(1,'selector')
    def test_cached_media_response_is_matched_by_asset(self):
        old='11111111-1111-1111-1111-111111111111'
        new='22222222-2222-2222-2222-222222222222'
        def response(asset): return json.dumps([['wrb.fr','as29s',json.dumps(['https://flow-content.google/video/'+asset+'?Expires=9999999999'])]],separators=(',',':'))
        with patch.object(f,'call',side_effect=[response(old),response(new),f.Stop('NO_MATCH')]):
            rows=f.network_video(1)
            self.assertEqual({r['asset'] for r in rows},{old,new})
            self.assertIn(new,next(r['url'] for r in rows if r['asset']==new))
    def test_changed_reference_file_stops_before_browser(self):
        image=f.STATE/'reference.png';image.write_bytes(b'new-bytes')
        job={'id':'frame','created':1,'status':'queued','tab':1,'prompt':'dance','quote':{'fingerprint':'approved'},'reference':{'path':str(image),'sha256':'previous-hash'}}
        f.put(job)
        with patch.object(f,'call',side_effect=AssertionError('browser must not run')):
            result=f.work(1)
        self.assertEqual(result['status'],'blocked')
        self.assertIn('起始图本地文件已改变',result['reason'])
        self.assertIsNone(result.get('submit_attempted'))
    def test_project_metadata_matches_visible_cards_without_clicks(self):
        old='11111111-1111-1111-1111-111111111111';new='22222222-2222-2222-2222-222222222222'
        scene=lambda title,asset:['scene-'+title,None,None,[title,None,None,None,asset,'generation']]
        payload=[None,[scene('New dancing clip',new),scene('Old clip',old)]]
        body=json.dumps([['wrb.fr','Zzl0ze',json.dumps(payload)]],separators=(',',':'))
        cards=[{'label':'New dancing clip'},{'label':'Old clip'}]
        with patch.object(f,'query',return_value=cards),patch.object(f,'call',return_value=body),patch.object(f,'click',side_effect=AssertionError('must not open cards')):
            rows=f.project_video_assets(1)
        self.assertEqual([r['asset'] for r in rows],[new,old])
    def test_completed_card_uses_metadata_without_refresh_or_old_card_clicks(self):
        j={'id':'fast','created':1,'status':'submitted','tab':1,'quote':{'project':'p','account':'a','selected':['x1']},'baseline':['old']}
        with patch.object(f,'tabcheck',return_value=('p','a')),patch.object(f,'query',side_effect=lambda tab,sel: [] if sel=='flow-pending-tile' else [{},{}]),patch.object(f,'project_video_assets',return_value=[{'asset':'new','origin':'generation'},{'asset':'old','origin':'generation'}]),patch.object(f,'refresh_completed_listing',side_effect=AssertionError('unneeded refresh')),patch.object(f,'download',return_value={'status':'complete','file':'/tmp/verified.mp4'}):
            result=f.watch(j,1)
        self.assertEqual(result['status'],'complete')
        self.assertEqual(result['asset'],'new')
    def test_image_download_uses_matched_card_and_real_extension(self):
        import shutil,time
        asset='11111111-1111-1111-1111-111111111111'
        url='https://flow-content.google/image/'+asset+'?Expires='+str(int(time.time()+3600))
        sample=sample_media('cup.jpg',1024,1024,video=False)
        def fetch(tab,candidate,temp,kind):
            self.assertEqual(candidate,url);self.assertEqual(kind,'image')
            shutil.copyfile(sample,temp)
            return {'status':200,'type':'image/jpeg'}
        with patch.object(f,'project_image_assets',return_value=[{'asset':asset,'url':url}]),patch.object(f,'fetch_media',side_effect=fetch),patch.object(f,'click',side_effect=AssertionError('native download forbidden')):
            result=f.download_image(1,asset,f.STATE/'image-result')
        self.assertEqual(Path(result['file']).suffix,'.jpg')
        self.assertEqual(result['media']['width'],1024)
        self.assertTrue(Path(result['file']).is_file())
    def test_image_watch_never_resubmits_and_delivers_image(self):
        old='11111111-1111-1111-1111-111111111111';new='22222222-2222-2222-2222-222222222222'
        j={'id':'image','created':1,'status':'submitted','tab':1,'kind':'image','quote':{'project':'p','account':'a','selected':['x1']},'baseline':[old]}
        cards=[{'asset':new},{'asset':old}]
        with patch.object(f,'tabcheck',return_value=('p','a')),patch.object(f,'query',return_value=[]),patch.object(f,'project_image_assets',return_value=cards),patch.object(f,'download_image',return_value={'status':'complete','file':'/tmp/image.jpg'}),patch.object(f,'click',side_effect=AssertionError('must not submit')):
            result=f.watch(j,1)
        self.assertEqual(result['status'],'complete')
        self.assertEqual(result['asset'],new)
    def test_visible_image_with_stale_metadata_refreshes_before_timeout(self):
        j={'id':'late-image','created':1,'status':'submitted','tab':1,'kind':'image',
           'quote':{'project':'p','account':'a','selected':['x1']},'baseline':['old']}
        with (patch.object(f,'tabcheck',return_value=('p','a')),
              patch.object(f,'query',return_value=[]),
              patch.object(f,'project_image_assets',side_effect=[[],[{'asset':'new'}]]),
              patch.object(f,'visible_new_image_ids',return_value=['new']),
              patch.object(f,'refresh_completed_listing') as refresh,
              patch.object(f,'download_image',return_value={'status':'complete','asset':'new','file':'/tmp/new.jpg'})):
            result=f.watch(j,1)
        refresh.assert_called_once()
        self.assertEqual(result['status'],'complete')
    def test_media_ref_ignores_signed_url_expiry(self):
        asset='11111111-1111-1111-1111-111111111111'
        one='https://flow-content.google/image/'+asset+'?Expires=1&Signature=A'
        two='https://flow-content.google/image/'+asset+'?Expires=2&Signature=B'
        self.assertEqual(f.media_ref(one),asset)
        self.assertEqual(f.media_ref(two),asset)
    def test_hidden_existing_assets_are_in_submission_baseline(self):
        asset='11111111-1111-1111-1111-111111111111'
        payload=[None,[[asset,None,None,['Existing image',None,None,None,asset,'generation']]]]
        body=json.dumps([['wrb.fr','Zzl0ze',json.dumps(payload)]],separators=(',',':'))
        with patch.object(f,'call',return_value=body): self.assertEqual(f.project_all_asset_ids(1),[asset])
    def test_video_attribution_requires_matching_prompt(self):
        j={'baseline':['old'],'kind':'video','prompt':'new request'}
        self.assertFalse(f.belongs_to_job(j,{'asset':'late-old','origin':'generation','prompt':'old request'}))
        self.assertFalse(f.belongs_to_job(j,{'asset':'upload','origin':None,'prompt':'new request'}))
        self.assertTrue(f.belongs_to_job(j,{'asset':'new','origin':'generation','prompt':'new request'}))
    def test_fixed_video_model_summary_supplies_native_resolution(self):
        self.assertEqual(f.displayed_video_settings('视频 · 720p · 8 秒'),('720','8'))
        self.assertIsNone(f.displayed_video_settings('视频 · 720p · 8 秒 视频 · 360p · 4 秒'))
    def test_project_records_bind_prompt_to_asset(self):
        asset='11111111-1111-1111-1111-111111111111'
        scene=[asset,None,None,['Video title',None,None,None,asset,'generation']]
        detail=[asset,None,None,None,None,[None,'new request']]
        body=json.dumps([['wrb.fr','Zzl0ze',json.dumps([None,[scene],[detail]])]],separators=(',',':'))
        with patch.object(f,'call',return_value=body): rows=f.project_records(1)
        self.assertEqual(rows[0]['prompt'],'new request')
    def test_multi_result_is_delivered_once_per_asset(self):
        assets=['11111111-1111-1111-1111-111111111111','22222222-2222-2222-2222-222222222222']
        j={'id':'two','created':1,'status':'generated','tab':1,'kind':'image','quote':{'selected':['image 图片','x2']},'assets':assets}
        def fake_download(tab,asset,path): return {'status':'complete','asset':asset,'file':str(path)+'.jpg'}
        with patch.object(f,'download_image',side_effect=fake_download) as download:
            result=f.deliver(j)
        self.assertEqual(result['status'],'complete')
        self.assertEqual(len(result['files']),2)
        self.assertEqual(download.call_count,2)
        self.assertEqual(f.get('two')['files'],result['files'])
    def test_duplicate_video_titles_are_matched_by_detail_asset(self):
        assets=['11111111-1111-1111-1111-111111111111','22222222-2222-2222-2222-222222222222']
        payload=[None,[[str(i),None,None,['Same title',None,None,None,asset,'generation']] for i,asset in enumerate(assets)]]
        body=json.dumps([['wrb.fr','Zzl0ze',json.dumps(payload)]],separators=(',',':'))
        def cards(tab,selector,*args):
            if ':nth-child(' in selector: return [{}]
            return [{'label':'Same title'},{'label':'Same title'}]
        with patch.object(f,'query',side_effect=cards),patch.object(f,'call',return_value=body),patch.object(f,'wait_detail'),patch.object(f,'expected_asset',side_effect=assets),patch.object(f,'click'):
            result=f.project_video_assets(1)
        self.assertEqual([r['asset'] for r in result],assets)
        self.assertEqual([r['position'] for r in result],[1,2])
    def test_duplicate_video_titles_match_thumbnail_without_clicks(self):
        assets=['11111111-1111-1111-1111-111111111111','22222222-2222-2222-2222-222222222222']
        scenes=[[str(i),None,None,['Same title',None,None,None,asset,'generation']] for i,asset in enumerate(assets)]
        details=[]
        for i,asset in enumerate(assets):
            media=[None,'same prompt',None,None,None,'https://lh3.googleusercontent.com/asb/thumb'+str(i)]
            details.append([asset,None,None,None,None,media])
        payload=[None,scenes,details]
        body=json.dumps([['wrb.fr','Zzl0ze',json.dumps(payload)]],separators=(',',':'))
        cards=[{'label':'Same title','thumb':'https://flow.google.com/asb/thumb0'},
               {'label':'Same title','thumb':'https://flow.google.com/asb/thumb1'}]
        with patch.object(f,'query',return_value=cards),patch.object(f,'call',return_value=body),patch.object(f,'click',side_effect=AssertionError('must not open cards')):
            result=f.project_video_assets(1)
        self.assertEqual([r['asset'] for r in result],assets)
    def test_uploaded_video_is_not_generation_output(self):
        asset='11111111-1111-1111-1111-111111111111'
        payload=[None,[[asset,None,None,['Uploaded video',None,None,None,asset,None]]]]
        body=json.dumps([['wrb.fr','Zzl0ze',json.dumps(payload)]],separators=(',',':'))
        with patch.object(f,'query',return_value=[{'label':'Uploaded video'}]),patch.object(f,'call',return_value=body):
            rows=f.project_video_assets(1)
        self.assertIsNone(rows[0]['origin'])
        self.assertEqual([r for r in rows if r['asset'] not in [] and r['origin']],[])
    def test_image_listing_keeps_generated_thumbnail_and_excludes_upload(self):
        generated='11111111-1111-1111-1111-111111111111';uploaded='22222222-2222-2222-2222-222222222222'
        rows=[{'asset':generated,'title':'Generated','origin':'generation'},{'asset':uploaded,'title':'Uploaded','origin':None}]
        cards=[{'asset':generated,'label':'Generated','url':'https://flow.google.com/asb/thumbnail'},
               {'asset':uploaded,'label':'Uploaded','url':'https://flow.google.com/asb/thumbnail'}]
        with patch.object(f,'query',return_value=cards),patch.object(f,'project_records',return_value=rows):
            result=f.project_image_assets(1)
        # 新版 Flow 的 /asb/ 缩略图地址会保留成 asb 字段供下载用；上传的图不进结果
        self.assertEqual(result,[{'asset':generated,'title':'Generated','url':None,'asb':'https://flow.google.com/asb/thumbnail'}])
    def test_public_assets_never_print_signed_media_urls(self):
        rows=[{'asset':'asset-id','title':'Generated','url':'https://flow-content.google/image/asset-id?Signature=secret'}]
        self.assertEqual(f.public_assets(rows,'image'),[{'asset':'asset-id','title':'Generated','kind':'image'}])
    def test_register_rendition_checks_real_resolution(self):
        asset='11111111-1111-1111-1111-111111111111'
        f.put({'id':'hd','created':1,'status':'complete','kind':'video','asset':asset,
               'media':{'format':{'duration':'4.01'}}})
        sample=sample_media('hd-1080.mp4',1920,1080)
        with self.assertRaisesRegex(f.Stop,'分辨率'):
            f.register_rendition('hd',sample,'720',asset)
        result=f.register_rendition('hd',sample,'1080',asset)
        self.assertEqual(result['media']['streams'][0]['width'],1920)
        self.assertEqual(f.get('hd')['renditions']['1080']['sha256'],result['sha256'])
if __name__=='__main__': unittest.main()


class BatchFixes(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.old=f.STATE; f.STATE=Path(self.temp.name)
    def tearDown(self):
        f.STATE=self.old; self.temp.cleanup()
    def test_image_full_urls_prefers_original(self):
        urls=f.image_full_urls('https://flow.google.com/asb/TOKEN_A=s1600-rw')
        self.assertEqual(urls[0],'https://flow.google.com/asb/TOKEN_A=s0')
        self.assertEqual(urls[-1],'https://flow.google.com/asb/TOKEN_A=s1600-rw')
        self.assertEqual(len(urls),4)
        self.assertEqual(f.image_full_urls('https://flow-content.google/image/x').__len__(),1)
        self.assertEqual(f.image_full_urls(''),[])
    def test_download_image_prefers_s0_and_real_extension(self):
        import shutil
        asset='11111111-1111-1111-1111-111111111111'
        sample=sample_media('cat.jpg',800,450,video=False)
        seen=[]
        def fetch(tab,candidate,temp,kind):
            seen.append(candidate); shutil.copyfile(sample,temp); return {'status':200,'type':'image/jpeg'}
        row={'asset':asset,'title':'t','url':None,'asb':'https://flow.google.com/asb/TOKEN_A=s1600-rw'}
        with patch.object(f,'project_image_assets',return_value=[row]),patch.object(f,'fetch_media',side_effect=fetch):
            result=f.download_image(1,asset,f.STATE/'out.png')
        self.assertTrue(seen[0].endswith('=s0'))
        self.assertEqual(Path(result['file']).suffix,'.jpg')
        self.assertTrue(Path(result['file']).is_file())
    def test_enqueue_job_overwrite_only_before_submit(self):
        q={'project':'p','account':'a','model':'m','selected':['image 图片','x1'],'credits':0,'ingredients':[]}
        q['fingerprint']=f.digest(q)
        j1=f.enqueue_job('p1','prompt one',q,'job-1',0); self.assertEqual(j1['status'],'queued')
        j2=f.enqueue_job('p1','prompt two',q,'job-1',0); self.assertEqual(j2['prompt'],'prompt two')
        jx=f.get('job-1'); jx['submit_attempted']=True; jx['status']='submitted'; f.put(jx)
        with self.assertRaisesRegex(f.Stop,'已提交过'): f.enqueue_job('p1','prompt three',q,'job-1',0)
    def test_configure_accepts_model_fixed_aspect(self):
        rows=[{'text':'image 图片','checked':'true'},{'text':'2K','checked':'true'},{'text':'中','checked':'true'},{'text':'x1','checked':'true'}]
        def q(tab,selector,*a,**kw):
            if selector=='[role=radio]': return rows
            if selector=='button[aria-label="设置触发器"]': return ['🍌 Nano Banana 3 crop_16_9 x1']
            if selector=='button[aria-label="选择模型系列"]': return ['🍌 Nano Banana 3']
            return []
        with patch.object(f,'tabcheck',return_value=('p','a')),patch.object(f,'snapshot',return_value='生成将消耗 0 个点数'),patch.object(f,'query',side_effect=q),patch.object(f,'click'),patch.object(f,'quote',return_value={'sentinel':1}):
            result=f.configure('p1',kind='image',model='Nano Banana 3',aspect='16:9',count=1)
        self.assertEqual(result,{'sentinel':1})
    def test_batch_runs_items_and_keeps_going_after_failure(self):
        plan={'tab':'p1','model':'Nano Banana 3','aspect':'16:9','approve_credits':0,
              'items':[{'id':'a','prompt_file':'p.txt','output':'out/a.jpg'},{'id':'b','prompt_file':'p.txt','output':'out/b.jpg'}]}
        (f.STATE/'p.txt').write_text('画一只羊毛毡小羊',encoding='utf-8')
        plan_path=f.STATE/'plan.json'; plan_path.write_text(json.dumps(plan,ensure_ascii=False),encoding='utf-8')
        def enq(tab,prompt,q,rid,approve,**kw):
            if rid=='b': raise f.Stop('boom')
            return {'id':rid,'status':'queued'}
        with patch.object(f,'tabcheck',return_value=('p','a')),patch.object(f,'attach_file',return_value={}), \
             patch.object(f,'configure',return_value={'credits':0}),patch.object(f,'quote',return_value={'credits':0}), \
             patch.object(f,'enqueue_job',side_effect=enq), \
             patch.object(f,'work',return_value={'status':'complete','file':'/tmp/a.jpg','asset':'x','assets':['x']}):
            result=f.batch(str(plan_path),timeout=5)
        self.assertEqual(result['ok'],1); self.assertEqual(result['total'],2)
        self.assertEqual(result['results'][1]['status'],'blocked')
        self.assertIn('boom',result['results'][1]['reason'])

class CardDownload(unittest.TestCase):
    asset='11111111-1111-1111-1111-111111111111'
    base='https://flow.google.com/asb/test'
    def test_card(self):
        row={'asset':self.asset,'url':self.base+'=s1600-rw'}
        with tempfile.TemporaryDirectory() as d, patch.object(f,'query',return_value=[row]), patch.object(f,'project_records',return_value=[dict(row,origin='generated')]):
            path=Path(d)/'result'
            def fetch(tab,url,temp,kind):
                f.subprocess.run(['ffmpeg','-loglevel','error','-f','lavfi','-i','color=blue:s=64x32','-frames:v','1','-c:v','png','-f','image2',str(temp)],check=True)
                return {'type':'image/png','status':200}
            with patch.object(f,'fetch_media',side_effect=fetch) as mock:
                r=f.download_image('p1',self.asset,path)
                self.assertEqual(mock.call_args_list[0].args[1],self.base+'=s0')
                self.assertEqual(r['media']['width'],64)
                self.assertTrue(path.with_suffix('.png').is_file())
            with patch.object(f,'call',return_value='{"ok":false,"status":403}') as mock:
                with self.assertRaises(f.DownloadDenied): f.download_image('p1',self.asset,path)
                mock.assert_called_once()
