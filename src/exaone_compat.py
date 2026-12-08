"""EXAONE-3.5 원격 코드 × transformers 5.24 캐시 인자 호환.

generate() 는 KV 캐시를 `cache=` 로 넘기지만 원격 코드의 forward 는 `past_key_values=` 만 읽는다.
이름이 어긋나면 캐시가 조용히 버려져 첫 토큰 뒤로 'iiii…' 같은 깨진 글자가 나온다.
"""
from functools import wraps


def fix_generation_cache(model):
    import inspect
    if "cache" in inspect.signature(model.forward).parameters:      # 원격 코드가 새 이름을 지원하면 필요 없음
        return model
    original = model.prepare_inputs_for_generation

    @wraps(original)
    def prepare(*args, **kwargs):
        inputs = original(*args, **kwargs)
        if "cache" in inputs:
            inputs["past_key_values"] = inputs.pop("cache")
        return inputs

    model.prepare_inputs_for_generation = prepare
    return model


def sanity_check(chat):
    """생성이 깨지지 않았는지 바로 확인한다. chat(messages, max_new_tokens) -> str"""
    out = chat([{"role": "user", "content": "대한민국의 수도는 어디야? 한 문장으로 답해."}], 40)
    assert "서울" in out and "iiii" not in out, f"EXAONE 생성이 깨졌다: {out!r}"
    print("생성 점검 통과:", out.strip()[:60])
