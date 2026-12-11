import hashlib
from pathlib import Path
from unittest.mock import patch

import pytest

from app import note_store


def test_frontmatter_and_block_tags() -> None:
    front, body = note_store.split_frontmatter(
        "---\ntags:\n  - one\n  - two\naliases: [x]\n---\n# Title\n\nBody\n"
    )
    assert body == ["# Title", "", "Body"]
    assert note_store.frontmatter_tags(front) == ["one", "two"]
    assert note_store.frontmatter_value(front, "aliases") == "[x]"


def test_title_body_and_render_preserve_extras() -> None:
    title, body = note_store.document_body(["# Real title", "", "Text"], "File.md")
    assert (title, body) == ("Real title", "Text")
    front = ["aliases: [x]", "tags: [old]", "item_id: old"]
    written = note_store.written_frontmatter(
        front, endeavour_id="e1", item_id=None, tags=["a"], created_at="now"
    )
    assert "aliases: [x]" in written
    assert "endeavour_id: e1" in written
    assert not any(line.startswith("item_id:") for line in written)
    assert note_store.frontmatter_tags(written) == ["a"]


def test_document_body_title_atx_closing_sequences() -> None:
    assert note_store.document_body(["# C#", "Sharp language."], "File.md")[0] == "C#"
    assert note_store.document_body(["# A title #", "Body"], "File.md")[0] == "A title"


def test_split_document_ignores_headings_inside_fences() -> None:
    fenced = ["```sh", "# install", "echo hi", "```", "", "# Real title"]
    assert note_store.split_document(fenced, "Note.md") == (
        "```sh\n# install\necho hi\n```",
        "Real title",
        "",
    )
    comment_only = ["~~~sh", "# install", "~~~"]
    assert note_store.split_document(comment_only, "Script.md") == (
        "",
        "Script",
        "~~~sh\n# install\n~~~",
    )
    assert note_store.document_body(fenced, "Note.md")[0] == "Real title"
    assert note_store.document_body(comment_only, "Script.md")[0] == "Script"
    assert note_store._has_heading(fenced) is True
    assert note_store._has_heading(comment_only) is False


def test_slug_collision_and_atomic_write(tmp_path: Path) -> None:
    assert note_store.note_slug(" Héllo, World! ") == "hello-world"
    assert note_store.note_slug("!!!") == "note"
    first = note_store.unique_path(tmp_path, "hello-world")
    first.write_text("x")
    assert note_store.unique_path(tmp_path, "hello-world").name == "hello-world-2.md"
    target = tmp_path / "note.md"
    note_store.atomic_write(target, "first", create=True)
    note_store.atomic_write(target, "second", create=False)
    assert target.read_text() == "second"
    assert (target.stat().st_mode & 0o777) == 0o600


def test_etag_and_read(tmp_path: Path) -> None:
    target = tmp_path / "note.md"
    target.write_text("---\ntags: [a]\n---\n# T\n\nBody\n")
    text, front, body, etag = note_store.read_note_file(target)
    assert front == ["tags: [a]"]
    assert body == ["# T", "", "Body"]
    assert etag == note_store.file_etag(text.encode())


def test_read_note_file_etag_hashes_raw_bytes(tmp_path: Path) -> None:
    target = tmp_path / "note.md"
    target.write_bytes(b"# T\n\nInvalid \xff byte\n")
    text, _front, _body, etag = note_store.read_note_file(target)
    assert "\ufffd" in text
    assert etag == hashlib.sha256(target.read_bytes()).hexdigest()


def test_written_frontmatter_replaces_block_tags() -> None:
    front = ["tags:", "  - old", "  - older", "keep: me"]
    written = note_store.written_frontmatter(
        front, endeavour_id="e1", item_id=None, tags=["new"], created_at="now"
    )
    assert written == [
        "tags: [new]",
        "keep: me",
        "endeavour_id: e1",
        "created_at: now",
    ]
    assert note_store.frontmatter_tags(written) == ["new"]


def test_frontmatter_links_reads_link_fields() -> None:
    front = ["endeavour_id: e1", "item_id: i1"]
    assert note_store.frontmatter_links(front) == ("e1", "i1")
    assert note_store.frontmatter_links(["tags: [a]"]) == (None, None)


def test_excerpt_strips_markdown_and_caps_length() -> None:
    assert note_store.excerpt_limit == 180
    body = [
        "# Heading skipped",
        "",
        (
            "> **Bold** [a link](https://x) ![img](pic.png) [[Wiki|Alias]] "
            "`code` _em_ ~del~"
        ),
    ]
    assert note_store.excerpt(body) == "Bold a link img Wiki|Alias code em del"
    capped = note_store.excerpt(["word " * 60])
    assert len(capped) <= note_store.excerpt_limit
    assert capped == ("word " * 36).rstrip()


def test_render_note_round_trips_through_split() -> None:
    front = ["aliases: [x]", "tags: [a, b]"]
    text = note_store.render_note(front, "Title", "Body text.")
    parsed_front, body = note_store.split_frontmatter(text)
    assert parsed_front == front
    assert note_store.document_body(body, "Title.md") == ("Title", "Body text.")


def test_scan_skips_hidden_files_and_outside_symlinks(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    (vault / "folder").mkdir(parents=True)
    (vault / ".obsidian").mkdir()
    (vault / "Visible.md").write_text("# Visible\n")
    (vault / ".secret.md").write_text("# Secret\n")
    (vault / ".obsidian" / "app.md").write_text("# Config\n")
    (vault / "folder" / "Nested.md").write_text("# Nested\n")
    outside = tmp_path / "outside.md"
    outside.write_text("# Outside\n")
    (vault / "escape.md").symlink_to(outside)

    found = sorted(relative for _, relative in note_store.scan_markdown(vault))
    assert found == ["Visible.md", "folder/Nested.md"]


def test_locate_resolves_paths_inside_the_vault(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    (vault / "Folder").mkdir(parents=True)
    note = vault / "Folder" / "Note.md"
    note.write_text("# Note\n")
    assert note_store.locate(vault, "Folder/Note.md") == note.resolve()


@pytest.mark.parametrize(
    "relative",
    [
        "../outside.md",
        "/etc/passwd",
        "..\\windows.md",
        ".hidden.md",
        "folder/../secret.md",
        "Note.txt",
        "Absent.md",
        "",
    ],
)
def test_locate_rejects_unsafe_relative_paths(tmp_path: Path, relative: str) -> None:
    vault = tmp_path / "vault"
    vault.mkdir()
    with pytest.raises(ValueError):
        note_store.locate(vault, relative)


def test_locate_rejects_symlinks_leaving_the_vault(tmp_path: Path) -> None:
    vault = tmp_path / "vault"
    vault.mkdir()
    outside = tmp_path / "outside.md"
    outside.write_text("# Outside\n")
    (vault / "escape.md").symlink_to(outside)
    with pytest.raises(ValueError):
        note_store.locate(vault, "escape.md")


def test_atomic_write_create_refuses_to_overwrite(tmp_path: Path) -> None:
    target = tmp_path / "note.md"
    note_store.atomic_write(target, "first", create=True)
    with pytest.raises(FileExistsError):
        note_store.atomic_write(target, "second", create=True)
    assert target.read_text() == "first"


def test_root_vault_and_writable_follow_the_environment(tmp_path: Path) -> None:
    vault_dir = tmp_path / "vault"
    vault_dir.mkdir()
    with patch.dict(
        "os.environ",
        {"HQ_NOTES_DIR": str(vault_dir), "HQ_VAULT_NAME": "TestVault"},
        clear=True,
    ):
        assert note_store.root() == vault_dir.resolve()
        assert note_store.vault() == "TestVault"
        assert note_store.writable() is True
    with patch.dict(
        "os.environ", {"HQ_NOTES_DIR": str(tmp_path / "absent")}, clear=True
    ):
        assert note_store.writable() is False
