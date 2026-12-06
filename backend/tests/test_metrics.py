import sys; from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent / "real_models"))
from metrics import cer, wer, edit_distance

def test_known_values():
    assert edit_distance("kitten", "sitting") == 3
    assert cer("abcd", "abcd") == 0 and cer("abcd", "abxd") == 0.25 and cer("abcd", "") == 1.0
    assert wer("the cat sat", "the dog sat") == 1 / 3 and wer("a  b\nc", "a b c") == 0   # whitespace-insensitive
