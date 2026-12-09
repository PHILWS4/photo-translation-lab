from scripts.analyze_ios_benchmark import render_html


def test_pilot_page_does_not_claim_old_device_samples_or_formal_results():
    summary = dict(phase="pilot", batch_id="new<&", input_sha256={"new-image": "x"},
                   formal_attempts=4, warmup_attempts=4, successes=0, errors=4,
                   output_consistency={"new-image": dict(distinct_ocr_outputs=0, distinct_translation_outputs=0)},
                   groups=[])
    page = render_html(summary)
    assert "试跑 4 次" in page and "1 张图片" in page
    assert "new&lt;&amp;" in page
    assert "iPhone 16 Pro" not in page
    assert "这五张" not in page and "球场规则" not in page
    summary["output_consistency"]["new-image"]["distinct_ocr_outputs"] = 2
    assert "存在多种 OCR 或译文输出的图片：new-image" in render_html(summary)
