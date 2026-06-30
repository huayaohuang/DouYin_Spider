"""note_parser 单元测试。"""
from xhs.note_parser import (
    extract_notes_from_search_payload,
    note_item_from_search,
    parse_count,
)


def test_parse_count_wan():
    assert parse_count("1.2万") == 12000
    assert parse_count("500") == 500
    assert parse_count(1000) == 1000


def test_note_item_from_search_card():
    payload = {
        "data": {
            "items": [
                {
                    "model_type": "note",
                    "id": "abc123",
                    "note_card": {
                        "type": "normal",
                        "display_title": "学生党平价护肤",
                        "desc": "空瓶回购清单",
                        "user": {"nickname": "护肤博主", "user_id": "u1"},
                        "interact_info": {
                            "liked_count": "1200",
                            "collected_count": "3500",
                            "comment_count": "88",
                            "shared_count": "10",
                        },
                        "tag_list": [{"name": "护肤"}, {"name": "平价"}],
                    },
                }
            ]
        }
    }
    items = extract_notes_from_search_payload(payload)
    assert len(items) == 1
    note = note_item_from_search(items[0])
    assert note["note_id"] == "abc123"
    assert note["title"] == "学生党平价护肤"
    assert note["collected_count"] == 3500
    assert note["type"] == "图文"
    assert "护肤" in note["tags"]
