"""Claude for planning and reading pages, metered against the spend cap.

"AI plans, code polices": every call returns a Pydantic model validated by the SDK, and the
callers then check it with deterministic rules before anything is trusted.
"""

from __future__ import annotations

import base64
import functools
import json
import mimetypes
import re
from collections.abc import Sequence
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from content_lab_factory.providers import connection
from content_lab_factory.providers.errors import provider_message
from content_lab_factory.spend import SpendBlocked, SpendGuard, llm_cost_usd

T = TypeVar("T", bound=BaseModel)
FALLBACK_BETA = "server-side-fallback-2026-07-01"
# Models that accept server-side refusal fallbacks (Haiku 5.5 does not).
FALLBACK_MODELS = {"claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5-2", "claude-fable-5-1"}
# Structured outputs compile the schema into a grammar and refuse a request ("Schema is too
# complex for compilation") past 24 optional fields or 16 unions. Bigger answers, such as a
# reel's design, go through a tool call instead and are checked here with Pydantic. The call
# can't be forced: Sonnet 5.5, Opus 5.5 and Fable answer tool_choice "tool"/"any" with a 400,
# so tool_choice stays "auto" and the system prompt says to answer only through the tool.
MAX_OPTIONAL = 24
MAX_UNIONS = 16
ANSWER_TOOL = "answer"
ANSWER_RULE = (
    f"\n\nGive your whole answer in one call to the `{ANSWER_TOOL}` tool, with no other text. "
    "Never answer in plain text."
)


class WriterUnavailable(RuntimeError):
    """No Claude credentials, or the provider failed; callers fall back to drafts."""


class NoConnection(WriterUnavailable):
    """The internet is gone: nothing was asked or paid, and it can be asked when it is back."""


class AnswerCutOff(WriterUnavailable):
    """The answer hit its token limit part way through, so none of it could be read."""


class AnswerUnreadable(WriterUnavailable):
    """An answer came back, but not in a form the app can use."""


# A script is worth asking for twice: without one there is no reel, and one stray answer used to
# end it (REEL_0046).
SCRIPTS = ("plan_reel", "rewrite_script")
KEPT_CHARS = 20_000
# Answers that take the AI longer to write than the three minutes a silent call is given. They
# arrive piece by piece and are sent once: the first good copy of a style was cut off after three
# minutes, asked again from the start twice, and used up the credit without the app counting it.
LONG = ("copy_style_kit",)

# Claude thinks before it answers and the thinking counts towards max_tokens, so a short
# answer can still be cut off. Reel 38's video check and reel 42's "does it get the point
# across" check were both lost this way without anyone knowing. Ask small calls once more
# with this much more room; bigger calls (a whole script or design) are not bought twice.
CUT_OFF_ROOM = 3
CUT_OFF_RETRY_LIMIT = 3000


class ClaudeWriter:
    def __init__(
        self,
        *,
        spend: SpendGuard,
        model: str,
        enabled: bool,
        client: Any | None = None,
        api_key: str | None = None,
    ) -> None:
        self.spend = spend
        self.model = model
        self.enabled = enabled or client is not None
        self._client = client
        self._api_key = api_key

    def use_key(self, api_key: str | None, *, enabled: bool) -> None:
        """Switch to a newly saved key (or back to the environment's) without a restart."""

        self._api_key = api_key
        self._client = None
        self.enabled = enabled

    def check(self) -> str:
        """A free call that proves the key works and can use the model. Returns the model."""

        info = self.client.models.retrieve(self.model)
        return str(getattr(info, "display_name", None) or getattr(info, "id", self.model))

    @property
    def client(self) -> Any:
        if self._client is None:
            import anthropic

            kwargs: dict[str, Any] = {"timeout": 180.0, "max_retries": 2}
            if self._api_key:
                kwargs["api_key"] = self._api_key
            self._client = anthropic.Anthropic(**kwargs)
        return self._client

    def estimate_gbp(
        self, *, input_tokens: int, output_tokens: int, model: str | None = None
    ) -> float:
        return self.spend.to_gbp(
            llm_cost_usd(
                model or self.model, input_tokens=input_tokens, output_tokens=output_tokens
            )
        )

    def structured(
        self,
        *,
        purpose: str,
        system: str,
        prompt: str,
        output: type[T],
        images: Sequence[Path] = (),
        subject: str | None = None,
        max_tokens: int = 8000,
        effort: str = "medium",
        estimate_input_tokens: int = 6000,
        model: str | None = None,
    ) -> T:
        # One model for both tries: a switch in Settings between them can't change the price.
        request: dict[str, Any] = {
            "purpose": purpose,
            "system": system,
            "prompt": prompt,
            "output": output,
            "images": images,
            "subject": subject,
            "effort": effort,
            "estimate_input_tokens": estimate_input_tokens,
            "model": model or self.model,
        }
        try:
            return self._ask(**request, max_tokens=max_tokens)
        except AnswerUnreadable as exc:
            if purpose not in SCRIPTS:
                raise
            try:
                return self._ask(**request, max_tokens=max_tokens)
            except SpendBlocked:
                raise exc from None
        except AnswerCutOff:
            if max_tokens > CUT_OFF_RETRY_LIMIT:
                raise
            try:
                return self._ask(**request, max_tokens=max_tokens * CUT_OFF_ROOM)
            except SpendBlocked as exc:
                raise WriterUnavailable("Claude returned an incomplete answer") from exc

    def _ask(
        self,
        *,
        purpose: str,
        system: str,
        prompt: str,
        output: type[T],
        images: Sequence[Path],
        subject: str | None,
        max_tokens: int,
        effort: str,
        estimate_input_tokens: int,
        model: str,
    ) -> T:
        if not self.enabled:
            raise WriterUnavailable("no Claude key configured")
        # Before any money is held: a picture that can't be read costs nothing.
        content: list[dict[str, Any]] = [_image_block(p) for p in images[:20]]
        content.append({"type": "text", "text": prompt})
        estimated_usd = llm_cost_usd(
            model,
            input_tokens=input_allowance(estimate_input_tokens, system, prompt, output)
            + 1600 * len(images),
            output_tokens=max_tokens,
        )
        reservation = self.spend.authorize(
            provider="anthropic",
            model=model,
            purpose=purpose,
            estimate_gbp=self.spend.to_gbp(estimated_usd),
            subject=subject,
        )
        import anthropic

        common: dict[str, Any] = {
            "model": model,
            "max_tokens": max_tokens,
            # The instructions are the same for every reel, so they are cached for five
            # minutes: later calls in a batch read them at a tenth of the input price
            # (a model's answer is the same with or without the cache).
            "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": content}],
            "output_config": {"effort": effort},
            **(
                {"betas": [FALLBACK_BETA], "fallbacks": "default"}
                if model in FALLBACK_MODELS
                else {}
            ),
        }
        # Claude rejects the nested reel plan even below its optional-field limits.
        by_tool = purpose in SCRIPTS or too_complex(output)
        if by_tool:
            asked = {
                **common,
                "system": system + ANSWER_RULE,
                "tools": [
                    {
                        "name": ANSWER_TOOL,
                        "description": "Give the whole answer in this one call.",
                        "input_schema": answer_schema(output, purpose),
                    }
                ],
                "tool_choice": {"type": "auto"},
            }
        else:
            asked = {**common, "output_format": output}
        long = purpose.startswith(LONG)
        try:
            if long:
                response = connection.reach(lambda: self._streamed(asked))
            elif by_tool:
                response = connection.reach(lambda: self.client.beta.messages.create(**asked))
            else:
                response = connection.reach(lambda: self.client.beta.messages.parse(**asked))
        except ValidationError:
            # The SDK can fail parsing a truncated response before returning usage.
            # It still ran the model. Keep the reserved amount against the reel.
            self.spend.record(
                provider="anthropic",
                model=model,
                purpose=purpose,
                cost_usd=estimated_usd,
                subject=subject,
                status="failed",
                reservation=reservation,
            )
            raise AnswerCutOff("Claude returned an incomplete answer") from None
        except BaseException as exc:
            if not isinstance(exc, anthropic.AnthropicError):
                self.spend.release(reservation)
                raise
            # No answer in time, or a line that dropped half way: Claude may have written it and
            # charged for it all the same. Counted at its most, so that the limit really holds.
            lost = isinstance(exc, anthropic.APITimeoutError) or (
                long and not isinstance(exc, anthropic.APIStatusError)
            )
            self.spend.record(
                provider="anthropic",
                model=model,
                purpose=purpose,
                cost_usd=estimated_usd if lost and not connection.never_left(exc) else 0.0,
                subject=subject,
                status="failed",
                reservation=reservation,
            )
            if connection.never_left(exc):
                raise NoConnection(connection.MESSAGE) from None
            raise WriterUnavailable(provider_message("Claude", exc)) from None
        usage = getattr(response, "usage", None)
        tokens = {
            "input_tokens": int(getattr(usage, "input_tokens", 0) or 0),
            "output_tokens": int(getattr(usage, "output_tokens", 0) or 0),
            "cache_read_tokens": int(getattr(usage, "cache_read_input_tokens", 0) or 0),
            "cache_write_tokens": int(getattr(usage, "cache_creation_input_tokens", 0) or 0),
        }
        model_used = str(getattr(response, "model", None) or model)
        self.spend.record(
            provider="anthropic",
            model=model_used,
            purpose=purpose,
            cost_usd=llm_cost_usd(model_used, **tokens),
            units=tokens,
            subject=subject,
            reservation=reservation,
        )
        if getattr(response, "stop_reason", None) == "refusal":
            raise WriterUnavailable("Claude declined this request")
        parsed = (
            _tool_answer(response, output) if by_tool else getattr(response, "parsed_output", None)
        )
        if parsed is None and getattr(response, "stop_reason", None) == "max_tokens":
            raise AnswerCutOff("Claude returned an incomplete answer")
        if parsed is None:
            if purpose in SCRIPTS:
                self._keep_unreadable(response, output, purpose, subject)
            raise AnswerUnreadable("Claude returned no usable answer")
        return parsed  # type: ignore[no-any-return]


    def _streamed(self, asked: dict[str, Any]) -> Any:
        import anthropic

        client = self.client.with_options(max_retries=0)
        with client.beta.messages.stream(**asked) as stream:
            try:
                return stream.get_final_message()
            except (anthropic.AnthropicError, ValidationError):
                raise
            except Exception as exc:
                # The line dropped half way: the SDK lets the network's own error through here.
                lost = anthropic.APIConnectionError(request=stream.response.request)
                raise lost from exc

    def _keep_unreadable(
        self, response: Any, output: type[BaseModel], purpose: str, subject: str | None
    ) -> None:
        """Save what came back and why it couldn't be read, so the cause can be found."""

        reply, problems = [], []
        for block in getattr(response, "content", None) or ():
            data = getattr(block, "input", None)
            reply.append(data if data is not None else str(getattr(block, "text", "") or ""))
            if isinstance(data, dict):
                try:
                    output.model_validate(data)
                except ValidationError as exc:
                    problems += [
                        f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()[:20]
                    ]
        detail = {
            "purpose": purpose,
            "stop_reason": str(getattr(response, "stop_reason", None) or ""),
            "problems": problems,
            "reply": json.dumps(reply, ensure_ascii=False, default=str)[:KEPT_CHARS],
        }
        self.spend.db.log_event(subject or "writer", "unreadable_answer", detail)


def input_allowance(estimate: int, system: str, prompt: str, output: type[BaseModel]) -> int:
    """The caller's estimate, or the real length of the request when that is longer. English
    runs at about four characters a token."""

    return max(estimate, (len(system) + len(prompt) + _schema_length(output)) // 4)


@functools.cache
def _schema_length(output: type[BaseModel]) -> int:
    if getattr(output, "BRIEFLY", False):
        return len(json.dumps(answer_schema(output, "design_reel")))
    return len(json.dumps(output.model_json_schema()))


@functools.cache
def too_complex(output: type[BaseModel]) -> bool:
    """True when structured outputs would refuse this schema as too complex to compile."""

    if getattr(output, "BY_TOOL", False):
        return True
    optional = unions = 0

    def walk(node: Any) -> None:
        nonlocal optional, unions
        if isinstance(node, dict):
            props = node.get("properties")
            if isinstance(props, dict):
                required = set(node.get("required") or ())
                optional += sum(1 for key in props if key not in required)
            if "anyOf" in node or "oneOf" in node:
                unions += 1
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(output.model_json_schema())
    return optional > MAX_OPTIONAL or unions > MAX_UNIONS


# The parts of a design with a long list of optional settings. Everything else keeps its fields.
_DESCRIBED = {
    "DLayer", "DBackground", "DStyle", "Person", "Present", "Act", "ThingMove", "Thing", "Animal",
    "Shot", "Weather",
}  # fmt: skip


def _untitled(node: Any) -> Any:
    """Without the "title" pydantic gives every field: its name again, a tenth of a script's schema."""

    if isinstance(node, dict):
        return {
            k: _untitled(v) for k, v in node.items() if not (k == "title" and isinstance(v, str))
        }
    return [_untitled(v) for v in node] if isinstance(node, list) else node


def answer_schema(output: type[BaseModel], purpose: str) -> dict[str, Any]:
    """Keep the scene structure but describe sparse drawing options in plain text."""
    schema: dict[str, Any] = _untitled(output.model_json_schema())
    if getattr(output, "BRIEFLY", False):
        schema = _briefly(schema)
    if purpose != "design_reel":
        return schema
    definitions = schema["$defs"]
    mentioned: dict[str, set[str]] = {}

    def describe(field: dict[str, Any], by: str) -> str:
        value = field.get("anyOf", [field])[0]
        if "items" in value:
            return f"list of {describe(value['items'], by)}"
        if "$ref" in value:
            name = value["$ref"].split("/")[-1]
            mentioned.setdefault(name, set()).add(by)
            return name
        return str(value.get("type", "value"))

    for name in _DESCRIBED & set(definitions):
        obj = definitions[name]
        props = obj["properties"]
        kept = [k for k in props if k in obj.get("required", ())]
        obj["description"] = "Use any relevant optional fields: " + "; ".join(
            f"{key} ({describe(field, name)}) {field.get('description', '')}".strip()
            for key, field in props.items()
            if key not in kept
        )
        obj["properties"] = {key: props[key] for key in kept}
        obj["additionalProperties"] = True

    # What only the prose mentions now is spelled out where it is mentioned.
    def used(node: Any) -> set[str]:
        if isinstance(node, dict):
            own = {node["$ref"].split("/")[-1]} if isinstance(node.get("$ref"), str) else set()
            return own.union(*(used(v) for v in node.values()))
        return set().union(*(used(v) for v in node)) if isinstance(node, list) else set()

    while spare := sorted(set(definitions) - used(schema)):
        for name in spare:
            nested = definitions.pop(name)
            text = nested.get("description", "") if name in _DESCRIBED else ""
            fields = [f"{k} ({describe(f, name)})" for k, f in nested["properties"].items()]
            for by in sorted(mentioned.get(name, ())):
                if by in definitions:
                    definitions[by]["description"] += f". {name}: " + ", ".join([*fields, text])
    return schema


def _briefly(node: Any) -> Any:
    """The same boxes in fewer tokens: no defaults, and a long list of names as words. Only for a form
    that reads a name it doesn't know as the nearest one it does."""

    if isinstance(node, list):
        return [_briefly(v) for v in node]
    if not isinstance(node, dict):
        return node
    names = node.get("enum")
    if isinstance(names, list) and len(names) > 8:
        told = str(node.get("description") or "").strip()
        words = "one of: " + " ".join(str(n) for n in names if n)
        return {"type": "string", "description": f"{told}. {words}" if told else words}
    return {k: _briefly(v) for k, v in node.items() if k != "default"}


def _tool_answer(response: Any, output: type[T]) -> T | None:
    """The answer tool's input (or JSON text) as the output model, keeping every valid part."""

    for block in getattr(response, "content", None) or ():
        if (
            getattr(block, "type", None) == "tool_use"
            and getattr(block, "name", None) == ANSWER_TOOL
        ):
            data = getattr(block, "input", None)
            if isinstance(data, str):
                try:
                    data = json.loads(data)
                except ValueError:
                    return None
            return salvage(output, _unwrapped(output, data)) if isinstance(data, dict) else None
    # Without a forced call the model may still write the answer as JSON text.
    text = "".join(
        str(getattr(b, "text", ""))
        for b in getattr(response, "content", None) or ()
        if getattr(b, "type", None) == "text"
    )
    return _from_text(output, text)


def _from_text(output: type[T], text: str) -> T | None:
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(text[start : end + 1])
    except ValueError:
        return None
    if isinstance(data, dict) and isinstance(data.get("input"), dict) and len(data) <= 2:
        data = data["input"]  # {"name": "answer", "input": {...}} written out as text
    return salvage(output, _unwrapped(output, data)) if isinstance(data, dict) else None


def reread(output: type[T], reply: str) -> T | None:
    """A reply saved by _keep_unreadable, read again: what the app accepts may have grown since."""

    try:
        blocks = json.loads(reply)
    except ValueError:  # longer than what is kept
        return None
    for data in blocks if isinstance(blocks, list) else ():
        text = data if isinstance(data, str) else json.dumps(data)
        if answer := _from_text(output, text):
            return answer
    return None


def _unwrapped(output: type[BaseModel], data: dict[str, Any]) -> dict[str, Any]:
    """The answer itself when it came inside one extra layer, e.g. {"repair": {...}} (REEL_0057)."""

    if len(data) == 1:
        [(name, inner)] = data.items()
        if name not in output.model_fields and isinstance(inner, dict):
            return inner
    return data


_NEXT_FIELD = re.compile(r'\s*</[\w-]+>\s*<parameter name="(\w+)">\s*')


def _untangled(output: type[BaseModel], data: dict[str, Any]) -> dict[str, Any]:
    """Fields run together by the marks between them, taken apart: REEL_0097's subject read
    'Tony watching footage</subject> <parameter name="subject_visuals">["old CRT TV", ...'."""

    out = dict(data)
    for name, value in data.items():
        text = value[0] if isinstance(value, list) and len(value) == 1 else value
        if not isinstance(text, str) or not _NEXT_FIELD.search(text):
            continue
        first, *rest = _NEXT_FIELD.split(text)
        for key, said in [(name, first), *zip(rest[::2], rest[1::2], strict=True)]:
            said = re.sub(r"\s*</[\w-]+>\s*$", "", said)
            if key in output.model_fields and (key == name or not data.get(key) or _NEXT_FIELD.search(str(data[key]))):  # fmt: skip
                try:
                    out[key] = json.loads(said) if said[:1] in "[{" else said
                except ValueError:
                    out[key] = said
    return out


def salvage(output: type[T], data: dict[str, Any], *, rounds: int = 40) -> T | None:
    """Validate, dropping each invalid piece (or the item that holds a missing field).

    A non-strict tool call follows the schema closely but not exactly. One wrong camera
    name should cost that one value, not the whole design: the police repairs the rest.
    """

    data = _untangled(output, json.loads(json.dumps(data)))
    for _ in range(rounds):
        try:
            return output.model_validate(data)
        except ValidationError as exc:
            errors = exc.errors()
        changed = False
        for err in errors:
            loc = list(err.get("loc") or ())
            if err.get("type") == "missing":
                loc = loc[:-1]
            elif err.get("type") in ("list_type", "model_type", "dict_type"):
                changed = _unwrap(data, _resolved(data, loc))
                if changed:
                    break
            changed = _drop(data, _resolved(data, loc)) or changed
            if changed:
                break  # locations shift once a list item goes; re-validate first
        if not changed:
            return None
    return None


def _unwrap(data: Any, path: list[Any]) -> bool:
    """A list or object written out as JSON text becomes the real thing, if the text is sound."""

    if not path:
        return False
    parent = data
    for part in path[:-1]:
        parent = parent[part]
    try:
        value = json.loads(parent[path[-1]])
    except (TypeError, ValueError):
        return _spilled(parent, path[-1])
    if not isinstance(value, list | dict):
        return False
    parent[path[-1]] = value
    return True


def _spilled(parent: Any, name: Any) -> bool:
    """One field's text that runs on into the fields after it: {"scenes": "[...], \"hook\": ...}"}.

    REEL_0074's rewrite came like that, whole and paid for, and was thrown away."""

    text = parent.get(name) if isinstance(parent, dict) else None
    if not isinstance(text, str):
        return False
    try:
        whole = json.loads(f"{{{json.dumps(name)}: {text}")
    except ValueError:
        return False
    if isinstance(whole.get(name), str):
        return False
    for key, value in whole.items():
        if key == name or key not in parent:
            parent[key] = value
    return True


def _resolved(data: Any, loc: list[Any]) -> list[Any]:
    """The longest prefix of a Pydantic error location that names real data."""

    path: list[Any] = []
    node = data
    for part in loc:
        in_dict = isinstance(node, dict) and part in node
        in_list = isinstance(node, list) and isinstance(part, int) and 0 <= part < len(node)
        if not (in_dict or in_list):
            continue  # union branch names and model names in the location
        node = node[part]
        path.append(part)
    return path


def _drop(data: Any, path: list[Any]) -> bool:
    if not path:
        return False
    parent = data
    for part in path[:-1]:
        parent = parent[part]
    last = path[-1]
    if isinstance(parent, dict) and last in parent:
        del parent[last]
        return True
    if isinstance(parent, list) and isinstance(last, int) and last < len(parent):
        parent.pop(last)
        return True
    return False


def _image_block(path: Path) -> dict[str, Any]:
    from PIL import Image

    mime = mimetypes.guess_type(path.name)[0] or "image/png"
    data = path.read_bytes()
    if mime not in ("image/png", "image/jpeg", "image/webp", "image/gif") or len(data) > 4_500_000:
        import io

        with Image.open(path) as img:
            img = img.convert("RGB")
            img.thumbnail((1568, 1568))
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=85)
        data, mime = buf.getvalue(), "image/jpeg"
    return {
        "type": "image",
        "source": {"type": "base64", "media_type": mime, "data": base64.b64encode(data).decode()},
    }
