"""参数集 / 配置快照哈希测试（TC-PAR-001/002/006）。"""

from __future__ import annotations

from app.services.hashing import canonical_json, content_hash


# TC-PAR-001 相同参数内容生成相同 hash（键顺序无关）
def test_same_content_same_hash_regardless_of_key_order():
    h1 = content_hash({"window_size": 1000, "threshold": 0.8})
    h2 = content_hash({"threshold": 0.8, "window_size": 1000})
    assert h1 == h2


# TC-PAR-002 内容变化生成不同 hash
def test_different_content_different_hash():
    assert content_hash({"a": 1}) != content_hash({"a": 2})


# 嵌套 dict 也按 key 排序
def test_nested_dict_sorted():
    a = content_hash({"outer": {"y": 1, "x": 2}})
    b = content_hash({"outer": {"x": 2, "y": 1}})
    assert a == b


# TC-PAR-006 哈希确定性 + unicode 稳定
def test_hash_is_stable_and_hex():
    params = {"温度": 23.1, "设备": ["d1", "d2"]}
    h = content_hash(params)
    assert h == content_hash(params)
    assert isinstance(h, str)
    assert len(h) == 64  # sha256 hex


def test_unicode_content_stable():
    assert content_hash({"k": "值"}) == content_hash({"k": "值"})


# 列表顺序敏感（语义：序列顺序有意义）
def test_list_order_matters():
    assert content_hash({"l": [1, 2]}) != content_hash({"l": [2, 1]})


def test_canonical_json_compact_and_sorted():
    assert canonical_json({"b": 1, "a": 2}) == '{"a":2,"b":1}'
