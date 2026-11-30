import copy

import pytest

from cryptopad import skinfile
from cryptopad.skinfile import SkinError, check_fragment, check_skin, read_skin_file, rest_svg, sprite_names, sprite_svg

from .helpers import KeyPair, skin


@pytest.fixture(scope="module")
def keys():
    return KeyPair()


def test_a_signed_skin_reads_back(keys):
    data = keys.sign_skin(skin())
    got = read_skin_file(data, keys.public)
    assert got["id"] == "test-skin"
    assert set(got["shapes"]) == {"ds", "ds4", "xb"}


def test_another_key_is_refused(keys):
    data = KeyPair().sign_skin(skin())
    with pytest.raises(SkinError, match="not made by the project"):
        read_skin_file(data, keys.public)


def test_a_changed_byte_breaks_the_signature(keys):
    data = bytearray(keys.sign_skin(skin()))
    data[-3] ^= 0x01
    with pytest.raises(SkinError):
        read_skin_file(bytes(data), keys.public)


def test_not_a_skin_and_too_large(keys):
    with pytest.raises(SkinError, match="not a controller skin"):
        read_skin_file(b"hello world" * 20, keys.public)
    with pytest.raises(SkinError):
        read_skin_file(b"PSKN\x01" + b"\0" * (skinfile.MAX_FILE + 1), keys.public)


def test_no_public_key_draws_nothing(keys):
    with pytest.raises(SkinError, match="knows no controller skins"):
        read_skin_file(keys.sign_skin(skin()), "")


@pytest.mark.parametrize("bad", [
    '<script>alert(1)</script>',
    '<path d="M0 0" onload="x"/>',
    '<image href="x.png"/>',
    '<path d="M0 0" fill="url(http://evil/x)"/>',
    '<path d="M0 0" style="fill:red"/>',
    'some text',
    '<g><path d="M0 0"/>',
    '<g></path>',
    '<path d="M0 0" fill="javascript:alert(1)"/>',
    '<text>hi</text>',
    '<path d="M0 0" fill="url(#a) url(x)"/>',
])
def test_fragments_skins_may_not_have(bad):
    assert check_fragment(bad) != ""


def test_fragments_skins_may_have():
    assert check_fragment('<g opacity="0.5"><path d="M0 0 L10 10" fill="url(#k0)" stroke="#fff" stroke-width="2"/></g>') == ""
    assert check_fragment("") == ""


def test_a_signed_skin_with_a_script_is_refused(keys):
    s = skin()
    s["shapes"]["xb"]["front"] = '<script>alert(1)</script>'
    with pytest.raises(SkinError, match="damaged"):
        read_skin_file(keys.sign_skin(s), keys.public)


def test_check_skin_needs_every_shape():
    s = skin()
    del s["shapes"]["ds4"]
    assert check_skin(s) == "no ds4 shape"
    s = skin()
    s["shapes"]["ds"]["press"]["jump"] = "<g/>"
    assert "a press of nothing" in check_skin(s)
    s = skin()
    s["version"] = True
    assert check_skin(s) == "no version"


def test_sprites_in_order_and_with_their_defs_only():
    s = skin()
    names = sprite_names(s, "ds")
    assert names == ["back", "press.l2", "front", "press.cross", "cap0", "cap0on", "cap1", "cap1on"]
    front = sprite_svg(s, "ds", "front")
    # front uses p0, which uses g0: both come along
    assert 'id="p0"' in front and 'id="g0"' in front
    back = sprite_svg(s, "ds", "back")
    assert "<defs></defs>" in back
    assert sprite_svg(s, "ds", "top") == ""
    assert front.startswith('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 600">')


def test_rest_picture_is_one_document():
    svg = rest_svg(skin(), "xb")
    assert svg.count("<svg") == 1
    assert "#00aa33" in svg  # the xb shape's own gradient


def test_numbers_in_view_box():
    s = copy.deepcopy(skin())
    s["shapes"]["ds"]["vb"] = [-34, -6.0, 868.5, 672]
    assert 'viewBox="-34 -6 868.5 672"' in sprite_svg(s, "ds", "back")
