"""Reviewer integration for Anki Desktop 26.09.5.

Private API dependencies: _onTypedAnswer, _getTypedAnswer, _answerCard,
_answerButtons and toggle_auto_advance. Never replaces _answerCard or scheduler.
Only explicitly routed UI actions enter binary grading. Direct calls by other
add-ons to the native review methods remain native.
"""
from dataclasses import dataclass
from functools import partial
from html import unescape
import json
import re
from uuid import uuid4

from aqt import gui_hooks, mw
from aqt.reviewer import ReviewerBottomBar
from aqt.utils import tooltip

from .grading import rating
from .settings import get_config, selected

PREFIX = 'anki-binary-grading:'
QUESTION_ID = 'abg-question-'
ANSWER_ATTR = 'data-abg-answer'


@dataclass
class Session:
    reviewer: object
    card: object
    raw_expected: str
    expected: str
    ignore_initial_case: bool
    token: str
    phase: str = 'question'
    provided: str | None = None
    ease: int | None = None


session: Session | None = None


def reset(*_):
    global session
    session = None


def current(s, state=None):
    r = s.reviewer
    return (session is s and mw.state == 'review' and mw.reviewer is r
            and r.card is s.card and (state is None or r.state == state))


def expected_text(r, raw):
    # With an empty provided answer, the native comparator returns just the
    # expected visible text, HTML-escaped. No similarity result is used.
    if not re.search(r"[<>&\n\r]|\[sound:", raw):
        return raw if raw.strip() else None
    out = mw.col.compare_answer(raw, '', True)
    match = re.fullmatch(r'<code id=typeans>([^<>]*)</code>', out, re.S)
    if match is None:
        return None
    value = unescape(match.group(1))
    return value if value.strip() else None


def card_will_show(text, card, kind):
    global session
    if kind == 'reviewQuestion':
        reset()
        r = mw.reviewer
        try:
            conf = get_config()
            raw = r.typeCorrect
            if (mw.state != 'review' or r.card is not card or r.auto_advance_enabled
                or not isinstance(raw, str) or not raw or not selected(card, conf)
                or len(re.findall(r'<input\b[^>]*\bid\s*=\s*["\']?typeans(?=[\s"\'>])', text, re.I)) != 1):
                return text
            expected = expected_text(r, raw)
            if expected is None:
                return text
            session = Session(r, card, raw, expected, conf['ignore_initial_case'], uuid4().hex)
            return text + f'<span hidden id="{QUESTION_ID}{session.token}"></span>'
        except Exception:
            reset()
            return text
    if kind == 'reviewAnswer':
        s = session
        if (s and current(s, 'answer') and s.phase == 'rendered'
                and f'{ANSWER_ATTR}="{s.token}"' in text):
            s.phase = 'ready'
        else:
            reset()
    return text


def native_reveal(s, value=None):
    if not current(s, 'question'):
        return
    reset()
    # No automatic rating is armed. Use native capture if the validated
    # DOM result was unavailable.
    if isinstance(value, str):
        s.reviewer._onTypedAnswer(value)
    else:
        s.reviewer._getTypedAnswer()


def reveal(s):
    if not current(s, 'question') or s.phase != 'question' or s.reviewer._refresh_needed is not None:
        return
    if s.reviewer.auto_advance_enabled:
        reset()
        s.reviewer._getTypedAnswer()
        return
    s.phase = 'capturing'
    marker = json.dumps(QUESTION_ID + s.token)
    js = f'''(() => {{
        const marker = document.getElementById({marker});
        const qa = document.getElementById('qa');
        const fields = document.querySelectorAll('#qa #typeans');
        if (!marker || !qa || !qa.contains(marker) || qa.style.opacity === '0'
            || fields.length !== 1 || !(fields[0] instanceof HTMLInputElement)) return null;
        const value = getTypedAnswer();
        return typeof value === 'string' && value === fields[0].value ? {{value}} : null;
    }})()'''

    def captured(result):
        if not current(s, 'question') or s.phase != 'capturing' or s.reviewer._refresh_needed is not None:
            return
        if (not isinstance(result, dict) or not isinstance(result.get('value'), str)
                or s.reviewer.typeCorrect != s.raw_expected or s.reviewer.auto_advance_enabled):
            native_reveal(s)
            return
        s.provided = result['value']
        s.ease = rating(s.expected, s.provided, s.ignore_initial_case)
        s.phase = 'revealing'
        s.reviewer._onTypedAnswer(s.provided)

    s.reviewer.web.evalWithCallback(js, captured)


def render_comparison(output, expected, provided, pattern):
    s = session
    if (not s or not current(s, 'answer') or s.phase != 'revealing'
            or not pattern or expected != s.raw_expected or provided != s.provided
            or s.reviewer.auto_advance_enabled or s.ease not in (1, 3)):
        return output
    # Preserve Anki's comparison and template styling verbatim, except
    # for an invisible data attribute on its existing comparison element.
    # If a different add-on replaces that element, fall back to native review.
    pattern = r"<code\b[^>]*\s+id\s*=\s*(?:\"typeans\"|'typeans'|typeans(?=[\s>]))[^>]*>"
    matches = list(re.finditer(pattern, output, re.I))
    if len(matches) != 1:
        return output
    pos = matches[0].end() - 1
    s.phase = 'rendered'
    return output[:pos] + f' {ANSWER_ATTR}="{s.token}"' + output[pos:]


def confirm(s):
    if (not current(s, 'answer') or s.phase != 'ready' or s.ease not in (1, 3)
            or s.reviewer._refresh_needed is not None):
        return
    if s.reviewer.auto_advance_enabled:
        return
    s.phase = 'checking'
    selector = json.dumps(f'code[{ANSWER_ATTR}="{s.token}"]')
    js = f'''(() => {{
        const qa = document.getElementById('qa');
        if (!qa || qa.style.opacity === '0') return false;
        return Array.from(qa.querySelectorAll({selector})).some(el => {{
            const style = getComputedStyle(el);
            return el.getClientRects().length > 0 && style.visibility === 'visible'
                && style.opacity !== '0';
        }});
    }})()'''

    def checked(visible):
        if not current(s, 'answer') or s.phase != 'checking' or s.reviewer._refresh_needed is not None:
            return
        if visible is not True or s.reviewer.auto_advance_enabled or not s.reviewer._states_mutated:
            s.phase = 'ready'
            return
        s.phase = 'committing'
        # Keep native scheduling, operation, review duration and revlog.
        try:
            s.reviewer._answerCard(s.ease)
        finally:
            # A different add-on may veto the native review operation.
            if current(s, 'answer') and s.phase == 'committing':
                s.phase = 'ready'

    s.reviewer.web.evalWithCallback(js, checked)


def bridge(handled, message, context):
    if handled[0]:
        return handled
    r = mw.reviewer
    is_reviewer = context is r or (isinstance(context, ReviewerBottomBar) and context.reviewer is r)
    if not is_reviewer:
        return handled
    s = session
    if message.startswith(PREFIX):
        if (isinstance(context, ReviewerBottomBar) and s and current(s, 'answer')
                and message == PREFIX + s.token):
            confirm(s)
        return (True, None)  # consume stale or duplicate custom button messages
    if s and current(s):
        if message == 'ans':
            if r.state == 'question':
                reveal(s)
            return (True, None)
        if message in ('ease1', 'ease2', 'ease3', 'ease4') and r.state == 'answer':
            return (True, None)  # old native button messages cannot grade this session
    return handled


def shortcuts(state, keys):
    if state != 'review':
        return
    r = mw.reviewer
    for i, (key, callback) in enumerate(keys):
        if (isinstance(callback, partial) and callback.func == r._answerCard):
            def guarded(cb=callback):
                if not (session and current(session, 'answer')):
                    cb()
            keys[i] = (key, guarded)
        elif callback == r.onEnterKey:
            def entered(k=key, cb=callback):
                s = session
                if not s or not current(s):
                    cb()
                elif k != ' ':
                    if r.state == 'question':
                        reveal(s)
                    elif r.state == 'answer':
                        confirm(s)
                # Space is not a confirmation key in the binary workflow.
            keys[i] = (key, entered)


def operation(changes, handler):
    s = session
    if (s and s.phase != 'question' and handler is not s.reviewer
            and (changes.study_queues or changes.note_text)):
        # Anki refreshes the reviewer itself. Invalidate any old pending
        # result but don't invalidate a newly presented question.
        reset()


def state_changed(new, old):
    if new != 'review':
        reset()


def setup_reviewer(r):
    if getattr(r, '_abg_installed', False):
        return
    original_buttons = r._answerButtons
    original_toggle = r.toggle_auto_advance

    def answer_buttons():
        s = session

        if s and current(s, 'answer') and s.phase in (
            'ready', 'checking', 'committing'
        ):
            command = PREFIX + s.token
            correct = s.ease == 3

            # Visual configuration
            color = '#16805D' if correct else '#C53D4D'
            icon = '✓' if correct else '×'
            label = (
                'Respuesta correcta'
                if correct
                else 'Respuesta incorrecta'
            )

            return f'''
                <style>
                    @keyframes abg-fade-in {{
                        from {{ opacity: 0; }}
                        to {{ opacity: 1; }}
                    }}

                    .abg-container {{
                        display: grid;
                        grid-template-columns:
                            minmax(100px, 1fr)
                            auto
                            minmax(100px, 1fr);
                        align-items: center;
                        width: 100%;
                        min-height: 52px;
                        box-sizing: border-box;
                        transform: translateY(10px);
                    }}

                    .abg-status {{
                        grid-column: 2;
                        justify-self: center;
                        display: inline-flex;
                        align-items: center;
                        justify-content: center;
                        gap: 9px;
                        padding: 8px 15px;
                        border-radius: 8px;
                        background: {color};
                        color: #FFFFFF;
                        font-size: 13px;
                        font-weight: 600;
                        line-height: 1.25;
                        white-space: nowrap;
                        box-shadow:
                            0 2px 5px rgba(0, 0, 0, 0.10);
                        animation:
                            abg-fade-in 120ms ease-out;
                    }}

                    .abg-icon {{
                        font-size: 18px;
                        font-weight: 700;
                        line-height: 1;
                    }}

                    .abg-continue {{
                        grid-column: 3;
                        justify-self: start;
                        display: inline-flex;
                        align-items: center;
                        justify-content: center;
                        gap: 5px;
                        margin: 0 0 0 12px;
                        padding: 5px 10px;
                        height: 28px;
                        min-width: 86px;
                        box-sizing: border-box;
                        border: 1px solid
                            rgba(128, 128, 128, 0.25);
                        border-radius: 6px;
                        background:
                            rgba(128, 128, 128, 0.10);
                        color: inherit;
                        font-size: 12px;
                        font-weight: 500;
                        cursor: pointer;
                        transition: background 120ms ease;
                    }}

                    .abg-continue:hover {{
                        background:
                            rgba(128, 128, 128, 0.20);
                    }}

                    .abg-continue:active {{
                        background:
                            rgba(128, 128, 128, 0.28);
                    }}

                    @media (prefers-reduced-motion: reduce) {{
                        .abg-status {{
                            animation: none;
                        }}

                        .abg-continue {{
                            transition: none;
                        }}
                    }}
                </style>

                <div class="abg-container">

                    <span class="abg-status" role="status">
                        <span
                            class="abg-icon"
                            aria-hidden="true"
                        >{icon}</span>
                        <span>{label}</span>
                    </span>

                    <button
                        id="defease"
                        class="abg-continue"
                        title="Enter"
                        onclick="pycmd('{command}');"
                    >
                        Continuar
                        <span aria-hidden="true">→</span>
                    </button>

                </div>
            '''

        return original_buttons()

    def toggle_auto():
        if session and current(session):
            tooltip('Desactiva Anki Binary Grading o sal de esta tarjeta para usar el avance automático.')
        else:
            original_toggle()

    r._answerButtons = answer_buttons
    r.toggle_auto_advance = toggle_auto
    r._abg_installed = True


def install():
    gui_hooks.reviewer_did_init.append(setup_reviewer)
    gui_hooks.card_will_show.append(card_will_show)
    gui_hooks.reviewer_will_render_compared_answer.append(render_comparison)
    gui_hooks.webview_did_receive_js_message.append(bridge)
    gui_hooks.state_shortcuts_will_change.append(shortcuts)
    gui_hooks.reviewer_will_end.append(reset)
    gui_hooks.reviewer_did_answer_card.append(reset)
    gui_hooks.operation_did_execute.append(operation)
    gui_hooks.state_did_change.append(state_changed)
