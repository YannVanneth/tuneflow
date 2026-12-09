import json
from pathlib import Path

from tuneflow_runner.modelfile import build_modelfile, read_chat_template, write_modelfile

FIXTURES = Path(__file__).parent / "fixtures" / "export"
CHATML = (FIXTURES / "chatml_template.jinja").read_text()
LLAMA3 = (
    "{{ bos_token }}{% for message in messages %}{{ '<|start_header_id|>' + message['role'] + "
    "'<|end_header_id|>\\n\\n' + message['content'] | trim + '<|eot_id|>' }}{% endfor %}"
)


def test_modelfile_points_at_first_quant(tmp_path):
    files = [tmp_path / "model-q4_k_m.gguf", tmp_path / "model-q8_0.gguf"]
    path = write_modelfile(tmp_path / "Modelfile", files, CHATML)
    text = path.read_text()
    assert text.splitlines()[0] == "FROM ./model-q4_k_m.gguf"
    assert "q8_0" not in text


def test_chatml_template_and_stop_token():
    text = build_modelfile("model-q4_k_m.gguf", CHATML)
    assert 'TEMPLATE """' in text
    assert "<|im_start|>assistant" in text
    assert 'PARAMETER stop "<|im_end|>"' in text


def test_llama3_template():
    text = build_modelfile("model-q4_k_m.gguf", LLAMA3)
    assert "<|start_header_id|>assistant<|end_header_id|>" in text
    assert 'PARAMETER stop "<|eot_id|>"' in text


def test_unknown_or_missing_template_falls_back_to_no_template():
    for template in (None, "", "{{ messages | tojson }}"):
        text = build_modelfile("model-q4_k_m.gguf", template)
        assert text.strip() == "FROM ./model-q4_k_m.gguf"


def test_read_chat_template_from_jinja_file_or_tokenizer_config(tmp_path):
    assert read_chat_template(tmp_path) is None
    (tmp_path / "tokenizer_config.json").write_text(json.dumps({"chat_template": LLAMA3}))
    assert read_chat_template(tmp_path) == LLAMA3
    (tmp_path / "chat_template.jinja").write_text(CHATML)
    assert read_chat_template(tmp_path) == CHATML


def test_read_chat_template_ignores_broken_tokenizer_config(tmp_path):
    (tmp_path / "tokenizer_config.json").write_text("{not json")
    assert read_chat_template(tmp_path) is None
