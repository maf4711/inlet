from __future__ import annotations

from pathlib import Path

from inlet.cli import main


def test_detect_cli(fixtures: Path, capsys) -> None:
    assert main(["detect", str(fixtures / "chatgpt.json")]) == 0
    out = capsys.readouterr().out
    assert "chatgpt" in out


def test_preview_and_import(fixtures: Path, tmp_path: Path, capsys) -> None:
    assert main(["preview", str(fixtures / "claude.json")]) == 0
    harbor = tmp_path / "harbor"
    grok = tmp_path / "grok"
    code = main(
        [
            "import",
            str(fixtures / "claude.json"),
            str(fixtures / "chatgpt.json"),
            "--harbor",
            str(harbor),
            "--grok-home",
            str(grok),
            "--sessions",
            "all",
        ]
    )
    assert code == 0
    assert (harbor / "archive.json").exists()
    assert (grok / "memory" / "inlet-imported" / "MEMORY.md").exists()
    assert main(["list", "--harbor", str(harbor)]) == 0
    listed = capsys.readouterr().out
    assert "Refactor" in listed or "Cologne" in listed


def test_dry_run_does_not_write(fixtures: Path, tmp_path: Path) -> None:
    harbor = tmp_path / "harbor"
    assert (
        main(
            [
                "import",
                str(fixtures / "perplexity.json"),
                "--harbor",
                str(harbor),
                "--grok-home",
                str(tmp_path / "g"),
                "--dry-run",
            ]
        )
        == 0
    )
    assert not harbor.exists()


def test_guides_and_doctor() -> None:
    assert main(["guides"]) == 0
    assert main(["doctor"]) == 0
