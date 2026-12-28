import os, sys
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'card'))
import folder

@pytest.fixture
def two(tmp_path):
    for name, fill in ('a', 1), ('b', 2):
        (tmp_path / name).mkdir(); (tmp_path / name / 'ffboot.bin').write_bytes(bytes([fill]) * 262144); (tmp_path / name / 'ffsys.bin').write_bytes(bytes(2048))
        folder.make(tmp_path / name, tmp_path / (name + '-card'))
    return tmp_path

def test_a_folder_made_here_fits(two):
    assert folder.check(two / 'a-card') and folder.check(two / 'b-card')

def test_the_start_file_of_another_version_is_found(two):
    (two / 'b-card' / 'FFAUTO.BIN').write_bytes((two / 'a-card' / 'FFAUTO.BIN').read_bytes())
    assert not folder.check(two / 'b-card')

def test_no_folder_is_written_over(two):
    with pytest.raises(FileExistsError): folder.make(two / 'a', two / 'b-card')
