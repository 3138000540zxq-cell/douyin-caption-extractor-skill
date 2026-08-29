from douyin_caption_extractor.ocr import (
    OcrFrame,
    build_rapidocr_kwargs,
    get_ocr_execution_providers,
    merge_ocr_frames,
    normalize_ocr_text,
    ocr_result_to_text,
    parse_crop_ratio,
)


def test_normalizes_ocr_text():
    assert normalize_ocr_text(" hello\n world  ") == "hello world"


def test_merges_repeated_ocr_frames_into_subtitle_segments():
    frames = [
        OcrFrame(time=0.0, text="first line"),
        OcrFrame(time=0.5, text=" first line "),
        OcrFrame(time=1.0, text=""),
        OcrFrame(time=1.5, text="second line"),
    ]

    segments = merge_ocr_frames(frames, frame_interval=0.5)

    assert [(item.start, item.end, item.text) for item in segments] == [
        (0.0, 1.0, "first line"),
        (1.5, 2.0, "second line"),
    ]


def test_parse_crop_ratio_accepts_left_top_width_height():
    assert parse_crop_ratio("0.05,0.50,0.90,0.42") == (0.05, 0.50, 0.90, 0.42)


def test_ocr_result_to_text_filters_low_confidence_items():
    result = [
        [[[0, 0]], "keep me", 0.92],
        [[[0, 0]], "noise", 0.2],
    ]

    assert ocr_result_to_text(result, min_score=0.5) == "keep me"


def test_build_rapidocr_kwargs_enables_cuda_for_all_models():
    assert build_rapidocr_kwargs("cuda") == {
        "det_use_cuda": True,
        "cls_use_cuda": True,
        "rec_use_cuda": True,
    }


def test_build_rapidocr_kwargs_enables_directml_for_all_models():
    assert build_rapidocr_kwargs("directml") == {
        "det_use_dml": True,
        "cls_use_dml": True,
        "rec_use_dml": True,
    }


def test_build_rapidocr_kwargs_auto_prefers_available_cuda():
    assert build_rapidocr_kwargs(
        "auto",
        available_providers=["CUDAExecutionProvider", "CPUExecutionProvider"],
    ) == {
        "det_use_cuda": True,
        "cls_use_cuda": True,
        "rec_use_cuda": True,
    }


def test_get_ocr_execution_providers_reads_onnxruntime(monkeypatch):
    class FakeOrt:
        @staticmethod
        def get_available_providers():
            return ["CUDAExecutionProvider", "CPUExecutionProvider"]

    monkeypatch.setitem(__import__("sys").modules, "onnxruntime", FakeOrt)

    assert get_ocr_execution_providers() == [
        "CUDAExecutionProvider",
        "CPUExecutionProvider",
    ]
