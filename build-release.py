"""BookVoice 发布包构建脚本。

用法:
    python build-release.py

会创建 dist/BookVoice-vX.X.X.zip 包含所有必需文件。
"""
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).parent
DIST = ROOT / "dist"

# 要包含的文件和目录
INCLUDE_PATTERNS = [
    "web.py",
    "cli.py",
    "requirements.txt",
    ".env.example",
    "启动BookVoice-发布版.bat",
    "README.md",
    "README_EN.md",
    "config.yaml",
    "core/**/*",
    "skills/**/*",
    "prompts/**/*",
    "static/**/*",
    "templates/**/*",
]

# 要排除的
EXCLUDE_PATTERNS = [
    "__pycache__",
    "*.pyc",
    ".pytest_cache",
    "*.egg-info",
    "tests",
    ".venv",
    ".env",
    "output",
    "dist",
    "build",
    "*.spec",
    "memory-bank",
    "decisions",
    "docs",
    "specs",
    ".claude",
    ".git",
]


def should_exclude(path: Path) -> bool:
    """检查路径是否应该排除。"""
    path_str = str(path)
    name = path.name

    for pattern in EXCLUDE_PATTERNS:
        if pattern.startswith("*"):
            if path_str.endswith(pattern[1:]):
                return True
        elif pattern in path_str.replace("\\", "/").split("/"):
            return True
        elif name == pattern:
            return True

    return False


def collect_files() -> list[Path]:
    """收集要打包的文件。"""
    files = []

    for pattern in INCLUDE_PATTERNS:
        if "*" in pattern:
            for p in ROOT.glob(pattern):
                if p.is_file() and not should_exclude(p):
                    files.append(p)
                elif p.is_dir():
                    for f in p.rglob("*"):
                        if f.is_file() and not should_exclude(f):
                            files.append(f)
        else:
            p = ROOT / pattern
            if p.exists() and not should_exclude(p):
                if p.is_file():
                    files.append(p)
                else:
                    for f in p.rglob("*"):
                        if f.is_file() and not should_exclude(f):
                            files.append(f)

    return sorted(set(files))


def main():
    """构建发布包。"""
    # 读取版本号
    import re
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    m = re.search(r'version\s*=\s*"([^"]+)"', pyproject)
    version = m.group(1) if m else "0.1.0"

    # 创建 dist 目录
    DIST.mkdir(exist_ok=True)

    # 输出文件
    output = DIST / f"BookVoice-v{version}.zip"

    print(f"构建 BookVoice v{version} 发布包...")
    print(f"输出: {output}")

    files = collect_files()
    print(f"共 {len(files)} 个文件")

    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in files:
            rel_path = f.relative_to(ROOT)
            zf.write(f, rel_path)
            print(f"  + {rel_path}")

    # 复制 README_RELEASE.txt
    readme = DIST / "README_RELEASE.txt"
    readme.write_text(f"""BookVoice v{version} 发布包
{'=' * 40}

使用方法:
1. 解压到任意目录
2. 确保已安装 Python 3.10+
3. 双击 "启动BookVoice-发布版.bat"
4. 首次运行会自动安装依赖
5. 浏览器打开 http://127.0.0.1:8000

配置 API Key:
1. 编辑 .env 文件
2. 填写 BOOKVOICE_LLM_BASE_URL、BOOKVOICE_LLM_API_KEY、BOOKVOICE_LLM_MODEL

GitHub: https://github.com/aimivv0/bookvoice
""", encoding="utf-8")

    print(f"\n完成! 文件大小: {output.stat().st_size / 1024 / 1024:.1f} MB")


if __name__ == "__main__":
    main()
