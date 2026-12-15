"""Install a clean copy without copying browser data or local jobs."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
FILES = ("SKILL.md", "README.md", "LICENSE", "flow-batch", "ego-bridge.mjs")


def main():
    parser = argparse.ArgumentParser(description="检查依赖并安装 Flow Skill")
    parser.add_argument("--check", action="store_true", help="只检查环境")
    parser.add_argument("--skills-dir", type=Path, default=Path.home()/".agents"/"skills")
    args = parser.parse_args()
    if sys.version_info < (3, 10):
        sys.exit("需要 Python 3.10 或更高版本")
    print("Python", sys.version.split()[0])
    missing = []
    for name in ("ego-browser", "ffmpeg", "ffprobe"):
        exe = shutil.which(name)
        if not exe and name == "ego-browser":
            exe = shutil.which(str(Path.home()/".local"/"bin"/name))
        print(name, exe or "未找到")
        if not exe:
            missing.append(name)
    if missing:
        sys.exit("请按 README 补齐依赖并重新打开终端。")
    subprocess.run([sys.executable, str(ROOT/"flow-batch"), "--help"],
                   stdout=subprocess.DEVNULL, check=True)
    if args.check:
        print("环境检查通过。未连接浏览器。")
        return
    parent = args.skills_dir.expanduser().resolve()
    dest = parent/"flow-skill"
    if dest.exists() or dest.is_symlink():
        sys.exit(f"已存在 {dest}，未覆盖。请查看 README 更新说明。")
    parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        staged = Path(tmp)/"flow-skill"
        staged.mkdir()
        for name in FILES:
            shutil.copy2(ROOT/name, staged/name)
        staged.rename(dest)
    print(f"安装完成 {dest}。请重新打开客户端并新建会话。")


if __name__ == "__main__":
    main()
