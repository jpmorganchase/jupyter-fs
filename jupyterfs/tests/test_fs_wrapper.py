from pathlib import Path

import pytest

from jupyterfs import fs


@pytest.fixture
def pyfs_instance():
    return fs(f"osfs://{Path(__file__).parent.resolve()!s}", "pyfs")


@pytest.fixture
def fsspec_instance():
    return fs(f"local://{Path(__file__).parent.resolve()!s}", "fsspec")


class TestFSWrapper:
    @pytest.mark.parametrize(
        "fs_url,type", [(f"osfs://{Path(__file__).parent.resolve()!s}", "pyfs"), (f"local://{Path(__file__).parent.resolve()!s}", "fsspec")]
    )
    def test_methods(self, fs_url, type):
        inst = fs(fs_url=fs_url, type=type)
        assert inst.exists("test_fs_wrapper.py")
        assert inst.isfile("test_fs_wrapper.py")
        assert inst.isdir("")
        assert inst.listdir("")
        assert inst.ls("")
        assert inst.read_text("test_fs_wrapper.py")
        assert inst.read_bytes("test_fs_wrapper.py")
        assert inst.open("test_fs_wrapper.py")

    def test_equivalence(self, pyfs_instance, fsspec_instance):
        assert pyfs_instance.read_text("test_fs_wrapper.py") == fsspec_instance.read_text("test_fs_wrapper.py")
        assert pyfs_instance.read_bytes("test_fs_wrapper.py") == fsspec_instance.read_bytes("test_fs_wrapper.py")
        assert pyfs_instance.open("test_fs_wrapper.py").read() == fsspec_instance.open("test_fs_wrapper.py").read()
        assert pyfs_instance.ls(".") == fsspec_instance.ls(".")
        assert pyfs_instance.listdir(".") == fsspec_instance.listdir(".")

    @pytest.mark.parametrize("protocol", ["local", "memory"])
    def test_list_files_by_name(self, protocol, tmp_path):
        inst = fs(f"{protocol}://{tmp_path.as_posix()}")
        inst.write_text("raw.csv", "one")
        assert inst.listdir("") == ["/raw.csv"]
        assert inst.ls("") == ["/raw.csv"]
