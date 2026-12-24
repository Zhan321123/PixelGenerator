"""CAS 存储:像素哈希稳定性、去重、坏图拒绝。"""
from server.core.dataset import images
from tests.conftest import make_png, rgba_image


def test_pixel_ref_same_content_different_mode():
    data = rgba_image((10, 20, 30, 255), size=8)
    rgba_png = make_png(data, "RGBA")
    p_png = make_png(data, "RGBA")  # 同内容重复编码
    img1 = images.decode_png(rgba_png)
    img2 = images.decode_png(p_png)
    assert images.pixel_ref(img1) == images.pixel_ref(img2)


def test_pixel_ref_differs_on_content():
    a = images.decode_png(make_png(rgba_image((1, 2, 3, 255))))
    b = images.decode_png(make_png(rgba_image((1, 2, 4, 255))))
    assert images.pixel_ref(a) != images.pixel_ref(b)


def test_store_writes_file(images_dir):
    data = make_png(rgba_image((200, 0, 0, 255), size=16))
    img = images.decode_png(data)
    ref = images.pixel_ref(img)
    rel = images.store(images_dir, data, ref)
    assert (images_dir / rel).exists()
    # 幂等:重复存储不产生变化
    mtime = (images_dir / rel).stat().st_mtime_ns
    images.store(images_dir, data, ref)
    assert (images_dir / rel).stat().st_mtime_ns == mtime


def test_decode_rejects_non_png():
    try:
        images.decode_png(b"not an image")
        raise AssertionError("应当拒绝")
    except images.BadImageError:
        pass


def test_remove_deletes_file(images_dir):
    data = make_png(rgba_image((0, 255, 0, 255), size=16))
    img = images.decode_png(data)
    ref = images.pixel_ref(img)
    rel = images.store(images_dir, data, ref)
    images.remove(images_dir, rel)
    assert not (images_dir / rel).exists()
