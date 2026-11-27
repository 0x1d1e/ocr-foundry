"""Tests for augmentation methods (unified registry)."""

from __future__ import annotations

import numpy as np
import pytest

from ocr_foundry.augmentation import (
    AUG_METHODS,
    apply_anisotropic_dilation,
    apply_background_texture,
    apply_blur,
    apply_brightness_contrast,
    apply_distortion,
    apply_elastic,
    apply_extrusion,
    apply_geo_warp,
    apply_gradient_illumination,
    apply_hsv,
    apply_jpeg_compression,
    apply_low_contrast_caption,
    apply_lowdpi,
    apply_luminous_halo,
    apply_morphological,
    apply_online_blur,
    apply_online_noise,
    apply_oversample,
    apply_perspective,
    apply_pixelation,
    apply_random_crop,
    apply_reverse,
    apply_rotation,
    apply_salt_pepper,
    apply_sauvola,
    apply_vertical_crop,
)


def _make_test_image(h: int = 48, w: int = 200, text_val: int = 0, bg_val: int = 255) -> np.ndarray:
    """Create a simple grayscale test image with text-like dark pixels."""
    img = np.full((h, w), bg_val, dtype=np.uint8)
    img[h // 4 : 3 * h // 4, w // 4 : 3 * w // 4] = text_val
    return img


class TestSauvola:
    def test_basic(self):
        img = _make_test_image()
        result = apply_sauvola(img, 0.5)
        assert result is not None
        assert result.shape == img.shape
        assert result.dtype == np.uint8

    def test_low_intensity(self):
        img = _make_test_image()
        result = apply_sauvola(img, 0.0)
        assert result is not None
        assert result.shape == img.shape

    def test_high_intensity(self):
        img = _make_test_image()
        result = apply_sauvola(img, 1.0)
        assert result is not None
        assert result.shape == img.shape

    def test_tiny_image_passes(self):
        img = _make_test_image(h=10, w=10)
        result = apply_sauvola(img, 0.5)
        assert result is not None


class TestGeoWarp:
    def test_basic(self):
        img = _make_test_image()
        result = apply_geo_warp(img, 0.5)
        assert result is not None
        assert result.shape == img.shape

    def test_zero_intensity(self):
        img = _make_test_image()
        result = apply_geo_warp(img, 0.0)
        assert result is not None

    def test_max_intensity(self):
        img = _make_test_image()
        result = apply_geo_warp(img, 1.0)
        assert result is not None


class TestVerticalCrop:
    def test_basic(self):
        img = _make_test_image()
        result = apply_vertical_crop(img, 0.5)
        assert result is not None
        assert result.shape == img.shape

    def test_zero_intensity(self):
        img = _make_test_image()
        result = apply_vertical_crop(img, 0.0)
        assert result is not None

    def test_grayscale_2d_branches(self):
        import random

        img = _make_test_image()
        before = img.copy()
        saw_top = False
        saw_bottom = False
        for seed in range(10):
            random.seed(seed)
            result = apply_vertical_crop(img, 0.5)
            assert result.shape == (48, 200)
            assert result.dtype == np.uint8
            np.testing.assert_array_equal(img, before)
            assert int(np.count_nonzero(result == 0)) > 0
            if result[0, 100] == 0:
                saw_top = True
                assert np.all(result[-16:, :] == 255)
            else:
                saw_bottom = True
                assert result[-1, 100] == 0
                assert np.all(result[:16, :] == 255)
        assert saw_top and saw_bottom

    def test_rgb_top_and_bottom_crop_preserve_shape_dtype_and_border(self):
        import random

        bg_rgb = np.array([245, 235, 220], dtype=np.uint8)
        ink_rgb = np.array([20, 30, 40], dtype=np.uint8)
        img = np.broadcast_to(bg_rgb, (48, 200, 3)).copy()
        img[12:36, 40:160] = ink_rgb
        before = img.copy()

        saw_top = False
        saw_bottom = False
        for seed in range(10):
            random.seed(seed)
            result = apply_vertical_crop(img, 0.5)
            assert result.shape == (48, 200, 3)
            assert result.dtype == np.uint8
            np.testing.assert_array_equal(img, before)
            assert int(np.count_nonzero(np.all(result == ink_rgb, axis=-1))) > 0
            if np.array_equal(result[0, 80], ink_rgb):
                saw_top = True
                np.testing.assert_array_equal(
                    result[-16:, :], np.broadcast_to(bg_rgb, (16, 200, 3))
                )
            else:
                saw_bottom = True
                np.testing.assert_array_equal(result[-1, 80], ink_rgb)
                np.testing.assert_array_equal(
                    result[:16, :], np.broadcast_to(bg_rgb, (16, 200, 3))
                )
        assert saw_top and saw_bottom

        # Also verify strongly tinted background (channel spread > 20) stays valid and non-blank.
        sepia_bg = np.array([242, 230, 205], dtype=np.uint8)
        sepia_ink = np.array([30, 20, 10], dtype=np.uint8)
        sepia_img = np.broadcast_to(sepia_bg, (48, 200, 3)).copy()
        sepia_img[12:36, 40:160] = sepia_ink
        for seed in (0, 1):
            random.seed(seed)
            sepia_out = apply_vertical_crop(sepia_img, 0.5)
            assert sepia_out.shape == (48, 200, 3)
            assert sepia_out.dtype == np.uint8
            assert int(np.count_nonzero(np.all(sepia_out == sepia_ink, axis=-1))) > 0
            np.testing.assert_array_equal(sepia_out[0, 0], sepia_bg)
            np.testing.assert_array_equal(sepia_out[-1, 0], sepia_bg)

    def test_renderer_rgb_vertical_crop(self, monkeypatch):
        import random
        from unittest.mock import MagicMock

        from ocr_foundry.config import AugMethodConfig, GenerationConfig
        from ocr_foundry.rendering import ImageRenderer

        bg_rgb = np.array([245, 235, 220], dtype=np.uint8)
        ink_rgb = np.array([20, 30, 40], dtype=np.uint8)
        img_rgb = np.broadcast_to(bg_rgb, (48, 200, 3)).copy()
        img_rgb[12:36, 40:160] = ink_rgb

        renderer = ImageRenderer(
            MagicMock(), GenerationConfig(color_mode=3, image_height=48, seed=42)
        )

        random.seed(1)
        top_out = renderer._apply_augmentation(img_rgb, "vertical_crop", 0.5, target_height=48)
        assert top_out is not None
        assert top_out.shape == (48, 200, 3)
        assert top_out.dtype == np.uint8
        np.testing.assert_array_equal(top_out[0, 80], ink_rgb)
        np.testing.assert_array_equal(top_out[-1, 80], bg_rgb)

        random.seed(0)
        bot_out = renderer._apply_augmentation(img_rgb, "vertical_crop", 0.5, target_height=48)
        assert bot_out is not None
        assert bot_out.shape == (48, 200, 3)
        assert bot_out.dtype == np.uint8
        np.testing.assert_array_equal(bot_out[0, 80], bg_rgb)
        np.testing.assert_array_equal(bot_out[-1, 80], ink_rgb)

        monkeypatch.setattr(renderer, "_render_clean", lambda *args: (img_rgb.copy(), 48, {}))
        random.seed(7)
        rendered = renderer.render_with_augmentations(
            "test", [("vertical_crop", AugMethodConfig(prob=1.0, min=0.5, max=0.5))]
        )
        assert len(rendered) == 1
        name, aug_img, meta = rendered[0]
        assert name == "vertical_crop"
        assert aug_img.shape == (48, 200, 3)
        assert aug_img.dtype == np.uint8
        assert meta["width"] == 200 and meta["height"] == 48
        assert int(np.count_nonzero(np.all(aug_img == ink_rgb, axis=-1))) > 0
        assert not np.array_equal(aug_img, img_rgb)
        np.testing.assert_array_equal(aug_img[0, 0], bg_rgb)
        np.testing.assert_array_equal(aug_img[-1, 0], bg_rgb)


class TestBlur:
    def test_basic(self):
        img = _make_test_image()
        result = apply_blur(img, 0.5)
        assert result is not None
        assert result.shape == img.shape

    def test_no_blur(self):
        img = _make_test_image()
        result = apply_blur(img, 0.0)
        assert result is not None


class TestRotation:
    def test_basic(self):
        img = _make_test_image()
        result = apply_rotation(img, 0.5)
        assert result is not None
        assert result.shape == img.shape

    def test_zero_intensity_near_noop(self):
        img = _make_test_image()
        result = apply_rotation(img, 0.0)
        assert result is not None
        assert result.shape == img.shape


class TestSaltPepper:
    def test_basic(self):
        img = _make_test_image()
        result = apply_salt_pepper(img, 0.5)
        assert result is not None
        assert result.shape == img.shape

    def test_zero_intensity(self):
        img = _make_test_image()
        result = apply_salt_pepper(img, 0.0)
        assert result is not None


class TestJPEGCompression:
    def test_basic(self):
        img = _make_test_image()
        result = apply_jpeg_compression(img, 0.5)
        assert result is not None
        assert result.shape == img.shape

    def test_high_quality(self):
        img = _make_test_image()
        result = apply_jpeg_compression(img, 0.0)
        assert result is not None

    def test_low_quality(self):
        img = _make_test_image()
        result = apply_jpeg_compression(img, 1.0)
        assert result is not None


class TestBackgroundTexture:
    def test_basic(self):
        img = _make_test_image()
        result = apply_background_texture(img, 0.5)
        assert result is not None
        assert result.shape == img.shape

    def test_zero_intensity(self):
        img = _make_test_image()
        result = apply_background_texture(img, 0.0)
        assert result is not None

    def test_multiple_runs_exercise_all_modes_2d(self):
        img = _make_test_image(h=64, w=256)
        for _ in range(50):
            res = apply_background_texture(img, 0.7)
            assert res is not None
            assert res.shape == img.shape
            assert res.dtype == np.uint8

    def test_multiple_runs_exercise_all_modes_rgb(self):
        img_2d = _make_test_image(h=64, w=256)
        img_rgb = np.stack([img_2d] * 3, axis=-1)
        for _ in range(50):
            res = apply_background_texture(img_rgb, 0.7)
            assert res is not None
            assert res.shape == img_rgb.shape
            assert res.dtype == np.uint8


class TestLowDPI:
    def test_basic(self):
        img = _make_test_image()
        result = apply_lowdpi(img, 0.5)
        assert result is not None
        assert result.shape == img.shape

    def test_zero_intensity(self):
        img = _make_test_image()
        result = apply_lowdpi(img, 0.0)
        assert result is not None


class TestOversample:
    def test_basic(self):
        img = _make_test_image()
        result = apply_oversample(img, 0.5)
        assert result is not None
        assert result.shape == img.shape


class TestLowContrastCaption:
    def test_basic(self):
        img = _make_test_image()
        result = apply_low_contrast_caption(img, 0.5)
        assert result is not None
        assert result.shape == img.shape
        assert result.dtype == np.uint8

    def test_zero_intensity(self):
        img = _make_test_image()
        result = apply_low_contrast_caption(img, 0.0)
        assert result is not None
        assert result.shape == img.shape

    def test_high_intensity_reduces_contrast(self):
        img = _make_test_image()
        result = apply_low_contrast_caption(img, 1.0)
        assert result is not None
        # Text (0) vs background (255) spread should shrink toward mid-gray.
        assert int(result.max()) - int(result.min()) < int(img.max()) - int(img.min())

    def test_tiny_image_passes(self):
        img = _make_test_image(h=3, w=3)
        result = apply_low_contrast_caption(img, 0.5)
        assert result is not None

    def test_rgb(self):
        img_2d = _make_test_image(h=48, w=200)
        img_rgb = np.stack([img_2d] * 3, axis=-1)
        result = apply_low_contrast_caption(img_rgb, 0.5)
        assert result is not None
        assert result.shape == img_rgb.shape


class TestDistortion:
    def test_basic(self):
        img = _make_test_image()
        result = apply_distortion(img, 0.5)
        assert result is not None
        assert result.shape == img.shape


class TestUnifiedRegistry:
    def test_has_28_methods(self):
        assert len(AUG_METHODS) == 28

    def test_expected_names(self):
        expected = {
            "sauvola",
            "geo_warp",
            "vertical_crop",
            "blur",
            "distortion",
            "albu_noise",
            "jpeg_compression",
            "rotation",
            "salt_pepper",
            "background_texture",
            "lowdpi",
            "oversample",
            "extreme_resize",
            "low_contrast_caption",
            "perspective",
            "elastic",
            "random_crop",
            "online_blur",
            "online_noise",
            "hsv",
            "reverse",
            "brightness_contrast",
            "pixelation",
            "gradient_illumination",
            "morphological",
            "anisotropic_dilation",
            "luminous_halo",
            "extrusion",
        }
        assert set(AUG_METHODS) == expected

    def test_all_callable(self):
        for name, fn in AUG_METHODS.items():
            assert callable(fn), f"{name} should be callable"

    def test_all_accept_image_and_intensity(self):
        img = _make_test_image()
        # Two methods deliberately change shape. extreme_resize's "intensity"
        # is an absolute target height in pixels, not a [0, 1] fraction, and
        # the resize back to line height happens in the rendering pipeline
        # (ImageRenderer._apply_augmentation), not in the aug function itself.
        # extrusion warps the page into a canvas sized from the projected quad,
        # which the pipeline likewise normalises back to line height.
        shape_preserving = {"extreme_resize", "extrusion"}
        for name, fn in AUG_METHODS.items():
            try:
                result = fn(img.copy(), 0.5)
                assert result is not None, f"{name} returned None"
                if name not in shape_preserving:
                    assert result.shape == img.shape, f"{name} changed shape"
            except Exception as e:
                pytest.fail(f"{name} raised {e}")


def _make_rgb_test_image(h: int = 48, w: int = 200) -> np.ndarray:
    """Create a simple RGB test image."""
    img = np.full((h, w, 3), 255, dtype=np.uint8)
    img[h // 4 : 3 * h // 4, w // 4 : 3 * w // 4] = 0
    return img


class TestPerspective:
    def test_basic(self):
        img = _make_test_image()
        result = apply_perspective(img, 0.5)
        assert result is not None
        assert result.shape == img.shape

    def test_zero_intensity(self):
        img = _make_test_image()
        result = apply_perspective(img, 0.0)
        assert result is not None

    def test_tiny_image(self):
        img = _make_test_image(h=5, w=5)
        result = apply_perspective(img, 0.5)
        assert result is not None


class TestElastic:
    def test_basic(self):
        img = _make_test_image()
        result = apply_elastic(img, 0.5)
        assert result is not None
        assert result.shape == img.shape

    def test_tiny_image(self):
        img = _make_test_image(h=5, w=5)
        result = apply_elastic(img, 0.5)
        assert result is not None


class TestRandomCrop:
    def test_basic(self):
        img = _make_test_image()
        result = apply_random_crop(img, 0.5)
        assert result is not None
        assert result.shape == img.shape

    def test_tiny_image(self):
        img = _make_test_image(h=3, w=10)
        result = apply_random_crop(img, 0.5)
        assert result is not None


class TestOnlineBlur:
    def test_basic(self):
        img = _make_test_image()
        result = apply_online_blur(img, 0.5)
        assert result is not None
        assert result.shape == img.shape

    def test_zero_intensity(self):
        img = _make_test_image()
        result = apply_online_blur(img, 0.0)
        assert result is not None


class TestOnlineNoise:
    def test_basic(self):
        img = _make_test_image()
        result = apply_online_noise(img, 0.5)
        assert result is not None
        assert result.shape == img.shape

    def test_zero_intensity(self):
        img = _make_test_image()
        result = apply_online_noise(img, 0.0)
        assert result is not None


class TestHSV:
    def test_basic_rgb(self):
        img = _make_rgb_test_image()
        result = apply_hsv(img, 0.5)
        assert result is not None
        assert result.shape == img.shape

    def test_grayscale_passthrough(self):
        img = _make_test_image()
        result = apply_hsv(img, 0.5)
        assert result is not None
        assert result.shape == img.shape


class TestReverse:
    def test_basic(self):
        img = _make_test_image()
        result = apply_reverse(img, 0.5)
        assert result is not None
        assert result.shape == img.shape

    def test_inverts_values(self):
        img = np.full((10, 10), 100, dtype=np.uint8)
        result = apply_reverse(img, 0.5)
        assert result[0, 0] == 155  # 255 - 100


class TestBrightnessContrast:
    def test_basic(self):
        img = _make_test_image()
        result = apply_brightness_contrast(img, 0.5)
        assert result is not None
        assert result.shape == img.shape

    def test_zero_intensity_near_noop(self):
        img = _make_test_image()
        result = apply_brightness_contrast(img, 0.0)
        assert result is not None


class TestPixelation:
    def test_basic(self):
        img = _make_test_image()
        result = apply_pixelation(img, 0.5)
        assert result is not None
        assert result.shape == img.shape

    def test_zero_intensity(self):
        img = _make_test_image()
        result = apply_pixelation(img, 0.0)
        assert result is not None


class TestGradientIllumination:
    def test_basic(self):
        img = _make_test_image()
        result = apply_gradient_illumination(img, 0.5)
        assert result is not None
        assert result.shape == img.shape

    def test_zero_intensity(self):
        img = _make_test_image()
        result = apply_gradient_illumination(img, 0.0)
        assert result is not None


class TestMorphological:
    def test_basic(self):
        img = _make_test_image()
        result = apply_morphological(img, 0.5)
        assert result is not None
        assert result.shape == img.shape

    def test_with_khmer_flag(self):
        img = _make_test_image()
        result = apply_morphological(img, 0.5, has_khmer=True)
        assert result is not None

    def test_low_intensity_small_kernel(self):
        img = _make_test_image()
        result = apply_morphological(img, 0.2)
        assert result is not None


class TestAnisotropicDilation:
    def test_basic(self):
        img = _make_test_image()
        result = apply_anisotropic_dilation(img, 0.5)
        assert result is not None
        assert result.shape == img.shape

    def test_high_intensity_larger_kernel(self):
        img = _make_test_image()
        result = apply_anisotropic_dilation(img, 0.9)
        assert result is not None


class TestLuminousHalo:
    def _rgb_fixture(self) -> np.ndarray:
        img = np.full((64, 180, 3), 255, dtype=np.uint8)
        img[20:44, 50:130] = 0
        return img

    def test_rgb_near_white_core_green_halo(self, monkeypatch):
        import ocr_foundry.augmentation as aug_mod

        monkeypatch.setattr(aug_mod.random, "random", lambda: 0.05)
        img = self._rgb_fixture()
        before = img.copy()
        result = apply_luminous_halo(img, 0.8)

        assert result.shape == img.shape
        assert result.ndim == 3
        assert result.dtype == np.uint8
        np.testing.assert_array_equal(img, before)

        core = result[31, 89]
        assert core.min() >= 235
        assert int(core.max()) - int(core.min()) <= 8

        near = result[17, 89]  # 3px outside the ink
        far = result[8, 89]
        assert int(near[1]) > int(near[0]) + 8
        assert int(near[1]) > int(near[2]) + 8
        near_excess = int(near[1]) - int(near[0])
        far_excess = int(far[1]) - int(far[0])
        assert near_excess > far_excess

        for corner in (result[0, 0], result[0, -1], result[-1, 0], result[-1, -1]):
            np.testing.assert_array_equal(corner, [255, 255, 255])

    def test_counters_stay_holes(self, monkeypatch):
        import ocr_foundry.augmentation as aug_mod

        monkeypatch.setattr(aug_mod.random, "random", lambda: 0.05)
        img = np.full((100, 100, 3), 220, dtype=np.uint8)
        img[15:85, 15:85] = 0
        img[35:65, 35:65] = 220
        result = apply_luminous_halo(img, 0.5)
        assert result.shape == img.shape
        # Stroke is filled; the hole is not.
        assert result[20, 50].min() >= 235
        assert abs(int(result[50, 50, 0]) - 220) < 8

    def test_hue_mostly_green(self):
        import random

        img = self._rgb_fixture()
        greens = 0
        for seed in range(40):
            random.seed(seed)
            result = apply_luminous_halo(img, 0.8)
            near = result[17, 89]
            if int(near[1]) > int(near[0]) and int(near[1]) > int(near[2]):
                greens += 1
        assert greens >= 24

    def test_grayscale_keeps_dark_core(self):
        img = np.full((48, 160), 255, dtype=np.uint8)
        img[16:32, 40:120] = 0
        result = apply_luminous_halo(img, 0.8)
        assert result.ndim == 2
        assert result.shape == img.shape
        assert result.dtype == np.uint8
        assert result[24, 80] < 40
        assert result[24, 80] < int(result[0, 0])
        assert result[0, 0] == 255

        gray = np.full((48, 160), 200, dtype=np.uint8)
        gray[16:32, 40:120] = 0
        gray_result = apply_luminous_halo(gray, 0.8)
        assert gray_result.shape == gray.shape
        assert gray_result[24, 80] < 40
        assert gray_result[24, 80] < 235
        assert gray_result[14, 80] > 200  # fringe just outside the ink
        assert gray_result[0, 0] == 200

    def test_dark_background_skips_white_fill(self, monkeypatch):
        import ocr_foundry.augmentation as aug_mod

        monkeypatch.setattr(aug_mod.random, "random", lambda: 0.05)
        img = np.full((48, 160, 3), 30, dtype=np.uint8)
        img[16:32, 40:120] = 220
        result = apply_luminous_halo(img, 0.8)
        assert result.shape == img.shape
        np.testing.assert_array_equal(result[24, 80], [220, 220, 220])

    def test_unchanged_on_empty_low_contrast_tiny_and_mostly_ink(self):
        blank = np.full((32, 32, 3), 255, dtype=np.uint8)
        np.testing.assert_array_equal(apply_luminous_halo(blank, 0.8), blank)

        faint = np.full((32, 48), 240, dtype=np.uint8)
        faint[8:24, 10:38] = 228
        np.testing.assert_array_equal(apply_luminous_halo(faint, 0.8), faint)

        tiny = np.zeros((2, 8), dtype=np.uint8)
        tiny[:, 2:6] = 255
        np.testing.assert_array_equal(apply_luminous_halo(tiny, 0.8), tiny)

        odd = np.zeros((8, 8, 4), dtype=np.uint8)
        np.testing.assert_array_equal(apply_luminous_halo(odd, 0.8), odd)

        mostly = np.zeros((40, 40), dtype=np.uint8)
        mostly[0, :] = 255
        mostly[-1, :] = 255
        mostly[:, 0] = 255
        mostly[:, -1] = 255
        np.testing.assert_array_equal(apply_luminous_halo(mostly, 0.8), mostly)

    def test_same_seed_same_result(self):
        import random

        img = self._rgb_fixture()
        random.seed(11)
        first = apply_luminous_halo(img, 0.8)
        random.seed(11)
        second = apply_luminous_halo(img, 0.8)
        np.testing.assert_array_equal(first, second)

        random.seed(12)
        other = apply_luminous_halo(img, 0.8)
        # Different seeds can land in the same hue bucket. At least one of a
        # handful must diverge, otherwise the draw is being ignored.
        diverged = not np.array_equal(first, other)
        for seed in range(13, 30):
            if diverged:
                break
            random.seed(seed)
            diverged = not np.array_equal(first, apply_luminous_halo(img, 0.8))
        assert diverged

    def test_not_rgb_preferred(self):
        from ocr_foundry.augmentation import _RGB_PREFERRED_METHODS

        assert "luminous_halo" not in _RGB_PREFERRED_METHODS

    def test_tall_khmer_line_keeps_ink_span(self):
        from pathlib import Path

        from ocr_foundry.config import GenerationConfig
        from ocr_foundry.fonts import FontManager
        from ocr_foundry.rendering import ImageRenderer

        fonts = Path(__file__).resolve().parent.parent / "fonts"
        if not (fonts / "khmer").is_dir() or not any((fonts / "khmer").iterdir()):
            pytest.skip("project fonts/ directory not available")

        cfg = GenerationConfig(
            fonts_dir=str(fonts),
            color_mode=3,
            image_height=96,
            bg_color_mode="default",
        )
        renderer = ImageRenderer(FontManager(language="mixed", fonts_dir=str(fonts)), cfg)
        text = "កិខីឃឹងឺចើឆោជេ"
        img = renderer.render(text, augment=False)
        if img is None:
            pytest.skip("Khmer line did not render")

        result = renderer._apply_augmentation(img, "luminous_halo", 0.8, target_height=img.shape[0])
        assert result is not None
        assert result.shape == img.shape

        bg = np.median(img.reshape(-1, img.shape[-1]), axis=0) if img.ndim == 3 else 255
        ink = np.max(np.abs(img.astype(np.int16) - bg), axis=2) > 28
        assert ink.any()
        ys, xs = np.nonzero(ink)

        out_dev = np.max(np.abs(result.astype(np.int16) - bg), axis=2)
        mark = out_dev > 8
        assert mark.any()
        oys, oxs = np.nonzero(mark)
        # Halo sits on the glyph. Nothing was cropped off the line.
        assert oys.min() <= ys.max() and oys.max() >= ys.min()
        assert oxs.min() <= xs.max() and oxs.max() >= xs.min()
        assert oys.min() >= 0 and oys.max() < result.shape[0]


class TestExtrusion:
    """Geometry-only 3D extrusion: warp, walls, shadow. Deterministic."""

    @staticmethod
    def _strip(h: int = 64, w: int = 420) -> np.ndarray:
        img = np.full((h, w), 245, dtype=np.uint8)
        for x in range(20, 400, 60):
            img[14:46, x : x + 36] = 20
        return img

    def test_uint8_grayscale_with_ink_inside_border(self):
        import random

        img = self._strip()
        random.seed(7)
        out = apply_extrusion(img, 0.8)
        assert out.dtype == np.uint8
        assert out.ndim == 2
        # Geometry ran: a new canvas came back, not the untouched input.
        assert out is not img
        assert out.shape != img.shape
        ink = out < 128
        assert ink.any()
        source_ink = int((img < 128).sum())
        # Warp + walls and perspective shrinking: no marks added or removed.
        assert 0.45 < int(ink.sum()) / source_ink < 1.6
        # The output carries a background margin, so nothing is clipped.
        assert not ink[0].any() and not ink[-1].any()
        assert not ink[:, 0].any() and not ink[:, -1].any()

    @staticmethod
    def _median_component_height(img: np.ndarray) -> float:
        import cv2

        mask = (img < 128).astype(np.uint8)
        count, _labels, stats, _centroids = cv2.connectedComponentsWithStats(
            mask, connectivity=8
        )
        heights = [
            int(stats[index, cv2.CC_STAT_HEIGHT])
            for index in range(1, count)
            if int(stats[index, cv2.CC_STAT_AREA]) >= 8
        ]
        assert heights
        return float(np.median(heights))

    @staticmethod
    def _baseline_slope(img: np.ndarray) -> float:
        """Slope of the per-column ink bottoms: 0 when the line is level."""
        ink = img < 128
        bottoms: list[tuple[float, float]] = []
        for x in np.flatnonzero(ink.any(axis=0)):
            rows = np.flatnonzero(ink[:, x])
            if rows.size >= 6:
                bottoms.append((float(x), float(rows.max())))
        assert len(bottoms) >= 20
        points = np.asarray(bottoms)
        return float(np.polyfit(points[:, 0], points[:, 1], 1)[0])

    @pytest.mark.parametrize("width", [371, 900])
    @pytest.mark.parametrize("intensity", [0.9, 0.5])
    def test_pipeline_preserves_glyph_height(self, width, intensity):
        """After the caller's fit-to-height resize, glyph size is preserved.

        The plate is fitted to the height *inside* the border, so the canvas
        comes back at the input height and the resize is ~1:1. The pose is
        damped to protect the same budget, which is why the tilt fades at
        wide aspects (see the tilt test).
        """
        import random
        from unittest.mock import MagicMock

        from ocr_foundry.config import GenerationConfig
        from ocr_foundry.rendering import ImageRenderer

        h = 48
        img = np.full((h, width), 245, dtype=np.uint8)
        for x in range(20, width - 40, 60):
            img[9:39, x : x + 22] = 20
        clean_height = self._median_component_height(img)
        assert clean_height == 30.0

        random.seed(7)
        raw = apply_extrusion(img, intensity)
        # Geometry ran, and the augmented canvas is the input height (the
        # margin lives inside it), so the pipeline resize scales by ~1.
        assert raw is not img
        assert raw.shape[0] <= 1.1 * h

        renderer = ImageRenderer(
            MagicMock(), GenerationConfig(color_mode=1, image_height=h)
        )
        out = renderer._resize_to_target(raw, h)
        assert out.shape[0] == h

        ratio = self._median_component_height(out) / clean_height
        assert ratio >= 0.85, f"post-pipeline glyph scale {ratio:.3f}"

    def test_pose_fit_defaults_to_damp(self):
        import random

        img = self._strip()
        random.seed(5)
        default = apply_extrusion(img, 0.8)
        random.seed(5)
        damp = apply_extrusion(img, 0.8, pose_fit="damp")
        np.testing.assert_array_equal(default, damp)

    def test_pose_fit_does_not_change_rng_draw_order(self):
        """Both modes consume exactly the same three pose draws.

        The pose is drawn before the geometry branch, so the seeded sequence
        (and therefore every later draw in the process) is identical.
        """
        import random

        img = self._strip()
        states = []
        for mode in ("damp", "zoom"):
            random.seed(3)
            apply_extrusion(img, 0.8, pose_fit=mode)
            states.append(random.getstate())
        assert states[0] == states[1]

    def test_pose_fit_zoom_trades_glyphs_for_tilt(self):
        """`zoom` keeps the canvas height but spends glyph size on the tilt.

        Same input, same seed: the sampled pose is identical, `damp` halves it
        until the glyph budget clears, `zoom` takes it whole. Both canvases
        come back at the input height, so the difference is the trade, not a
        resize.
        """
        import random
        from unittest.mock import MagicMock

        from ocr_foundry.config import GenerationConfig
        from ocr_foundry.rendering import ImageRenderer

        h, w = 48, 900
        img = np.full((h, w), 245, dtype=np.uint8)
        for x in range(20, w - 40, 60):
            img[9:39, x : x + 22] = 20
        clean_height = self._median_component_height(img)

        renderer = ImageRenderer(
            MagicMock(), GenerationConfig(color_mode=1, image_height=h)
        )
        measured: dict[str, tuple[float, float]] = {}
        for mode in ("damp", "zoom"):
            random.seed(7)
            raw = apply_extrusion(img, 0.9, pose_fit=mode)
            assert raw is not img
            assert raw.shape[0] <= 1.1 * h, f"{mode} canvas {raw.shape}"
            border_ink = raw < 128
            assert not border_ink[0].any() and not border_ink[-1].any()
            assert not border_ink[:, 0].any() and not border_ink[:, -1].any()
            out = renderer._resize_to_target(raw, h)
            assert out.shape[0] == h
            measured[mode] = (
                self._median_component_height(out) / clean_height,
                self._baseline_slope(out),
            )

        damp_ratio, damp_slope = measured["damp"]
        zoom_ratio, zoom_slope = measured["zoom"]
        assert damp_ratio >= 0.85, f"damp glyph scale {damp_ratio:.3f}"
        assert zoom_ratio < damp_ratio, f"zoom glyph scale {zoom_ratio:.3f}"
        assert abs(zoom_slope) > 5 * abs(damp_slope), (
            f"zoom slope {zoom_slope:.4f} vs damp {damp_slope:.4f}"
        )

    def test_aspect_beyond_documented_bound_returns_input(self):
        """A line longer than 4096:1 is left untouched, not shrunken."""
        h = 32
        width = int(h * 4096) + 8
        img = np.full((h, width), 255, dtype=np.uint8)
        img[8:24, 20 : width - 40] = 20
        assert apply_extrusion(img, 0.9) is img

    def test_rgb_preserves_channels(self):
        img = np.stack([self._strip()] * 3, axis=-1)
        out = apply_extrusion(img, 0.8)
        assert out.dtype == np.uint8
        assert out.ndim == 3
        assert out.shape[2] == 3
        assert (out < 128).any()

    def test_face_color_ink_keeps_rendered_pixels(self):
        img = np.stack([self._strip()] * 3, axis=-1)
        img[self._strip() < 128] = (180, 20, 20)
        out = apply_extrusion(img, 0.8, face_color="ink")
        assert out.ndim == 3
        # The face still carries the original red ink, not a flat sample.
        core = out.reshape(-1, 3)
        reddish = (core[:, 0] > 120) & (core[:, 1] < 90) & (core[:, 2] < 90)
        assert reddish.sum() > 40

    def test_tilts_baseline_and_scales_glyph_height(self):
        """At a canvas tall enough for the glyph budget, the full pose shows.

        On the 48 px OCR canvas the fixed border leaves only ~87% of the
        height for the plate, so the same pose is damped hard to keep glyph
        size; that tradeoff is covered by the pipeline glyph test.
        """
        import random

        h, w = 128, 420
        img = np.full((h, w), 245, dtype=np.uint8)
        for x in range(20, w - 40, 60):
            img[49:79, x : x + 22] = 20

        random.seed(3)
        out = apply_extrusion(img, 1.0, depth=0.25, yaw=30.0, pitch=22.0)
        ink = out < 128
        assert ink.any()

        columns = np.flatnonzero(ink.any(axis=0))
        bottoms: list[tuple[float, float]] = []
        heights: list[float] = []
        for x in columns:
            rows = np.flatnonzero(ink[:, x])
            if rows.size < 6:
                continue
            bottoms.append((float(x), float(rows.max())))
            heights.append(float(rows.size))
        assert len(bottoms) > 20

        # Baseline tilts: per-column ink bottoms are not horizontal.
        points = np.asarray(bottoms)
        slope = float(np.polyfit(points[:, 0], points[:, 1], 1)[0])
        assert abs(slope) > 0.02

        # Perspective scales glyph height monotonically across the page.
        # Per-column extents are noisy at glyph edges; compare band medians.
        values = np.asarray(heights)
        third = len(values) // 3
        left = float(np.median(values[:third]))
        middle = float(np.median(values[third : 2 * third]))
        right = float(np.median(values[2 * third :]))
        bands = (left, middle, right)
        assert abs(bands[0] - bands[2]) >= 2.0
        assert bands == tuple(sorted(bands)) or bands == tuple(sorted(bands, reverse=True))

    def test_noop_guards_return_input_unchanged(self):
        blank = np.full((48, 200), 255, dtype=np.uint8)
        np.testing.assert_array_equal(apply_extrusion(blank, 0.8), blank)

        faint = np.full((48, 200), 240, dtype=np.uint8)
        faint[10:38, 20:180] = 228
        np.testing.assert_array_equal(apply_extrusion(faint, 0.8), faint)

        short = np.full((48, 200), 255, dtype=np.uint8)
        short[20:24, 20:180] = 0
        np.testing.assert_array_equal(apply_extrusion(short, 0.8), short)

        mostly = np.zeros((48, 96), dtype=np.uint8)
        mostly[1:-1, 1:-1] = 255
        np.testing.assert_array_equal(apply_extrusion(mostly, 0.8), mostly)

        odd = np.zeros((48, 96, 4), dtype=np.uint8)
        odd[:, 20:60] = 255
        np.testing.assert_array_equal(apply_extrusion(odd, 0.8), odd)

    def test_noop_guards_return_input_unchanged_in_zoom(self):
        """`zoom` skips damping, not the guards: the same inputs pass through."""
        cases = []
        cases.append(np.full((48, 200), 255, dtype=np.uint8))
        faint = np.full((48, 200), 240, dtype=np.uint8)
        faint[10:38, 20:180] = 228
        cases.append(faint)
        short = np.full((48, 200), 255, dtype=np.uint8)
        short[20:24, 20:180] = 0
        cases.append(short)
        mostly = np.zeros((48, 96), dtype=np.uint8)
        mostly[1:-1, 1:-1] = 255
        cases.append(mostly)
        odd = np.zeros((48, 96, 4), dtype=np.uint8)
        odd[:, 20:60] = 255
        cases.append(odd)
        for case in cases:
            np.testing.assert_array_equal(
                apply_extrusion(case, 0.8, pose_fit="zoom"), case
            )

    def test_same_seed_same_result(self):
        import random

        img = self._strip()
        random.seed(11)
        first = apply_extrusion(img, 0.8)
        random.seed(11)
        second = apply_extrusion(img, 0.8)
        np.testing.assert_array_equal(first, second)

        diverged = False
        for seed in range(12, 30):
            random.seed(seed)
            if not np.array_equal(first, apply_extrusion(img, 0.8)):
                diverged = True
                break
        assert diverged

    def test_registry_uses_python_implementation(self):
        from ocr_foundry.augmentation import PYTHON_AUG_METHODS

        assert AUG_METHODS["extrusion"] is apply_extrusion
        assert PYTHON_AUG_METHODS["extrusion"] is apply_extrusion

    def test_guarded_for_short_text(self):
        from ocr_foundry.augmentation import TEXT_HEIGHT_GUARDED_METHODS

        assert "extrusion" in TEXT_HEIGHT_GUARDED_METHODS

    @staticmethod
    def _solid_components(img: np.ndarray) -> int:
        """Connected blobs of solid ink.

        Only pixels at least 81% of the way from paper to ink count, so the
        bilinear blend inside a surviving gap is not mistaken for a wall. The
        rendered line is two-tone, so this is a legibility measure: two marks
        fused by a thin grey bridge are one blob, as an OCR decoder sees them.
        """
        import cv2

        mask = (img < 48).astype(np.uint8)
        count, _labels, stats, _centroids = cv2.connectedComponentsWithStats(
            mask, connectivity=8
        )
        return sum(
            1
            for index in range(1, count)
            if int(stats[index, cv2.CC_STAT_AREA]) >= 8
        )

    @staticmethod
    def _dense_line(gap: int = 2, h: int = 48, w: int = 240) -> np.ndarray:
        """Six-pixel bars, *gap* pixels apart, inside a 48 px canvas."""
        img = np.full((h, w), 255, dtype=np.uint8)
        x = 10
        while x + 6 <= w - 10:
            img[15:33, x : x + 6] = 0
            x += 6 + gap
        return img

    def test_dense_gaps_keep_components_separate(self, monkeypatch):
        """`depth=0.5` is capped at half the 2 px gap; glyphs stay separate.

        At 18 px ink height the configured depth is 9 px, and walls that deep
        bridge 2 px gaps and collapse the whole line into a few blobs. The
        clamp uses 1 px, and the pipeline keeps every bar its own component.
        The unclamped draw below proves the assertion tests the cap, not the
        resampling.
        """
        import random
        from unittest.mock import MagicMock

        import ocr_foundry.augmentation as augmentation
        from ocr_foundry.config import ExtrusionConfig, GenerationConfig
        from ocr_foundry.rendering import ImageRenderer

        img = self._dense_line()
        clean = self._solid_components(img)
        assert clean >= 20

        cfg = ExtrusionConfig(prob=1.0, min=0.3, max=0.9, depth=0.5)
        renderer = ImageRenderer(
            MagicMock(), GenerationConfig(color_mode=1, image_height=img.shape[0])
        )

        random.seed(21)
        out = renderer._apply_augmentation(
            img, "extrusion", 0.9, img.shape[0], method_cfg=cfg
        )
        assert out is not None
        assert self._solid_components(out) >= clean

        monkeypatch.setattr(augmentation, "_EXTRUSION_GAP_DEPTH_RATIO", 10.0)
        random.seed(21)
        unclamped = renderer._apply_augmentation(
            img, "extrusion", 0.9, img.shape[0], method_cfg=cfg
        )
        assert unclamped is not None
        assert self._solid_components(unclamped) < clean

    def test_sparse_line_uses_full_configured_depth(self):
        """Wide gaps leave the knob in charge: walls grow with `depth`."""
        import random

        from ocr_foundry.augmentation import _extrusion_depth_px

        sparse = np.full((48, 300), 255, dtype=np.uint8)
        for x in range(10, 290, 30):
            sparse[17:31, x : x + 6] = 0
        sparse_ink = sparse < 128
        # 14 px ink height: 0.2 -> 2.8 px, 0.4 -> 5.6 px. No gap is narrow
        # enough to cap either value.
        assert _extrusion_depth_px(0.2, 14, sparse_ink) == pytest.approx(2.8)
        assert _extrusion_depth_px(0.4, 14, sparse_ink) == pytest.approx(5.6)

        dense_ink = self._dense_line() < 128
        assert _extrusion_depth_px(0.5, 18, dense_ink) == pytest.approx(1.0)

        blob = np.zeros((48, 120), dtype=bool)
        blob[10:40, 20:80] = True
        assert _extrusion_depth_px(0.5, 30, blob) == pytest.approx(15.0)

        # The rendered wall geometry follows the same value: the cast shadow
        # is scaled from it, so a deeper knob covers more shaded paper.
        shaded = []
        for depth in (0.2, 0.4):
            random.seed(21)
            out = apply_extrusion(sparse, 0.9, depth=depth, pose_fit="damp")
            shaded.append(int(((out > 128) & (out < 238)).sum()))
        assert shaded[1] > shaded[0]


class TestMethodKnobForwarding:
    """Method-specific config fields reach the augmentation function as kwargs."""

    def test_extrusion_knobs_forwarded(self, monkeypatch):
        from unittest.mock import MagicMock

        import ocr_foundry.rendering as rendering_mod
        from ocr_foundry.config import ExtrusionConfig, GenerationConfig
        from ocr_foundry.rendering import ImageRenderer

        received: dict[str, object] = {}

        def fake(img, intensity, **kwargs):
            received.update(kwargs)
            return img

        monkeypatch.setitem(rendering_mod.AUG_METHODS, "extrusion", fake)
        renderer = ImageRenderer(MagicMock(), GenerationConfig(color_mode=1))
        img = np.full((48, 200), 255, dtype=np.uint8)
        method_cfg = ExtrusionConfig(
            prob=1.0,
            min=0.3,
            max=0.9,
            depth=0.2,
            yaw=30.0,
            pitch=20.0,
            shadow=0.7,
            face_color="ink",
        )
        out = renderer._apply_augmentation(img, "extrusion", 0.5, method_cfg=method_cfg)
        assert out is not None
        assert received == {
            "depth": 0.2,
            "yaw": 30.0,
            "pitch": 20.0,
            "shadow": 0.7,
            "face_color": "ink",
            "pose_fit": "damp",
        }

    def test_generic_method_receives_no_kwargs(self, monkeypatch):
        from unittest.mock import MagicMock

        import ocr_foundry.rendering as rendering_mod
        from ocr_foundry.config import AugMethodConfig, GenerationConfig
        from ocr_foundry.rendering import ImageRenderer

        received: dict[str, object] = {}

        def fake(img, intensity, **kwargs):
            received.update(kwargs)
            return img

        monkeypatch.setitem(rendering_mod.AUG_METHODS, "distortion", fake)
        renderer = ImageRenderer(MagicMock(), GenerationConfig(color_mode=1))
        img = np.full((48, 200), 255, dtype=np.uint8)
        out = renderer._apply_augmentation(
            img, "distortion", 0.5, method_cfg=AugMethodConfig(prob=1.0, min=0.1, max=0.9)
        )
        assert out is not None
        assert received == {}

    def test_non_dataclass_config_does_not_abort(self, monkeypatch):
        # Deliberately pass a non-dataclass to exercise the renderer's
        # fallback when no method-specific dataclass fields can be read.
        from unittest.mock import MagicMock

        import ocr_foundry.rendering as rendering_mod
        from ocr_foundry.config import GenerationConfig
        from ocr_foundry.rendering import ImageRenderer

        received: list[dict[str, object]] = []

        def fake(img, intensity, **kwargs):
            received.append(dict(kwargs))
            return img

        class DuckConfig:
            enabled = True
            prob = 1.0

            @staticmethod
            def sample_intensity():
                return 0.5

        monkeypatch.setitem(rendering_mod.AUG_METHODS, "distortion", fake)
        renderer = ImageRenderer(MagicMock(), GenerationConfig(color_mode=1))
        img = np.full((48, 200), 255, dtype=np.uint8)
        results = renderer.augment_image(img, [("distortion", DuckConfig())])  # ty: ignore[invalid-argument-type]
        assert results and results[0][0] == "distortion"
        assert received == [{}]

    def test_augment_image_forwards_knobs(self, monkeypatch):
        from unittest.mock import MagicMock

        import ocr_foundry.rendering as rendering_mod
        from ocr_foundry.config import ExtrusionConfig, GenerationConfig
        from ocr_foundry.rendering import ImageRenderer

        received: list[dict[str, object]] = []

        def fake(img, intensity, **kwargs):
            received.append(dict(kwargs))
            return img

        monkeypatch.setitem(rendering_mod.AUG_METHODS, "extrusion", fake)
        renderer = ImageRenderer(MagicMock(), GenerationConfig(color_mode=1))
        img = np.full((48, 200), 255, dtype=np.uint8)
        method_cfg = ExtrusionConfig(prob=1.0, min=0.3, max=0.9, depth=0.18)
        results = renderer.augment_image(img, [("extrusion", method_cfg)])
        assert results and results[0][0] == "extrusion"
        assert received and received[0]["depth"] == 0.18


class TestAlbumentationsFailureLogging:
    """A failing albumentations pipeline must fall back to the input image and
    log at DEBUG (not raise, not fail silently without a trace)."""

    def test_apply_blur_logs_debug_on_failure(self, monkeypatch, caplog):
        import logging

        import ocr_foundry.augmentation as aug_mod

        def _raise(*args, **kwargs):
            raise RuntimeError("boom")

        monkeypatch.setattr(aug_mod.A, "OneOf", _raise)
        img = _make_test_image()

        with caplog.at_level(logging.DEBUG, logger="ocr_foundry.augmentation"):
            result = apply_blur(img, 0.5)

        np.testing.assert_array_equal(result, img)
        assert any(
            "apply_blur" in record.message and record.levelno == logging.DEBUG
            for record in caplog.records
        )

    def test_apply_distortion_logs_debug_on_failure(self, monkeypatch, caplog):
        import logging

        import ocr_foundry.augmentation as aug_mod

        def _raise(*args, **kwargs):
            raise RuntimeError("boom")

        monkeypatch.setattr(aug_mod.A, "OneOf", _raise)
        img = _make_test_image()

        with caplog.at_level(logging.DEBUG, logger="ocr_foundry.augmentation"):
            result = apply_distortion(img, 0.5)

        np.testing.assert_array_equal(result, img)
        assert any(
            "apply_distortion" in record.message and record.levelno == logging.DEBUG
            for record in caplog.records
        )
