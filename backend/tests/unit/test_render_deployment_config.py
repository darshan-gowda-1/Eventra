import re
from pathlib import Path


def test_render_container_healthcheck_uses_platform_port() -> None:
    dockerfile = Path(__file__).resolve().parents[2] / "Dockerfile"
    content = dockerfile.read_text(encoding="utf-8")
    match = re.search(r"HEALTHCHECK[\s\S]*?(?=\n\nCMD)", content)

    assert match is not None
    assert 'os.getenv("PORT", "8000")' in match.group()
    assert "127.0.0.1:8000" not in match.group()
