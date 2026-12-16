import json
import os
import shutil
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.config import HEADERS, SEED_ROWS, SHEET_NAME, load_settings
from app.guards import ALLOWED_TOOLS
from app.llm import LLMError
from app.main import create_app
from fake_llm import FakeLLM


@pytest.fixture
def setup(tmp_path):
    settings = load_settings()
    path = tmp_path / 'requests.xlsx'
    shutil.copy(settings.excel_path, path)
    settings = replace(settings, excel_path=path, demo_mode=False)
    app = create_app(settings)
    with TestClient(app) as client:
        yield app, client, settings


def call(name, args, ident='c1'):
    return {'id': ident, 'type': 'function', 'function': {'name': name, 'arguments': json.dumps(args, ensure_ascii=False)}}


def answer(*calls, text=None):
    return {'role': 'assistant', 'content': text, 'tool_calls': list(calls)}


def install(app, *responses):
    fake = FakeLLM(responses)
    app.state.agent.llm = fake
    return fake


def common(settings):
    return {'path': str(settings.excel_path), 'sheet': SHEET_NAME}


def read(client, app, settings):
    async def do():
        return await app.state.mcp.call('read_range', {**common(settings), 'range': 'A1:D5'})
    return client.portal.call(do).structured['values']


def test_scenarios_and_order(setup):
    app, client, settings = setup
    base = common(settings)
    add = {**base, 'at': 'A5', 'rows': [[104, 'Анна Смирнова', 'ноутбук сильно тормозит', 'Новый']]}
    fake = install(app, answer(call('read_range', {**base, 'range': 'A1:D4'}, 'r'), call('write_range', add, 'w')), answer(text='Добавлено'), answer(call('write_range', {**base, 'at': 'D5', 'rows': [['В работе']]})), answer(text='Изменено'), answer(call('read_range', {**base, 'range': 'A1:D5'})), answer(text='Соколова и Смирнова: 2'))
    response = client.post('/api/chat', json={'message': 'Добавь заявку Анны'}).json()
    assert '104' in response['reply'] and response['pending_confirmation']
    assert read(client, app, settings)[:4] == [HEADERS, *SEED_ROWS]
    assert {t['function']['name'] for t in fake.received[0][1]} == set(ALLOWED_TOOLS)
    assert fake.received[0][0][0]['role'] == 'system'
    pid = response['pending_confirmation']['id']
    assert client.post('/api/chat/confirm', json={'pending_id': pid, 'approve': True}).json()['reply'] == 'Добавлено'
    assert [m['tool_call_id'] for m in fake.received[1][0] if m['role'] == 'tool'] == ['r', 'w']
    response = client.post('/api/chat', json={'message': 'Измени статус'}).json()
    assert 'Новый' in response['reply'] and 'В работе' in response['reply']
    client.post('/api/chat/confirm', json={'pending_id': response['pending_confirmation']['id'], 'approve': True})
    rows = read(client, app, settings)
    assert rows[:4] == [HEADERS, *SEED_ROWS] and rows[4] == [104, 'Анна Смирнова', 'ноутбук сильно тормозит', 'В работе']
    response = client.post('/api/chat', json={'message': 'Покажи заявки в работе'}).json()
    assert 'Соколова' in response['reply'] and 'Смирнова' in response['reply'] and '2' in response['reply']
    assert any(item['tool'] == 'read_range' and item['ok'] for item in response['tool_calls'])


@pytest.mark.parametrize('mode', ['reject', 'stale', 'expire', 'new'])
def test_pending_safety(setup, mode):
    app, client, settings = setup
    args = {**common(settings), 'at': 'D2', 'rows': [['В работе']]}
    fake = install(app, answer(call('write_range', args)), answer(text='Операция отменена'))
    pending = client.post('/api/chat', json={'message': 'Измени'}).json()['pending_confirmation']
    if mode == 'stale':
        async def change():
            await app.state.mcp.call('write_range', {**args, 'rows': [['Готово']]})
        client.portal.call(change)
    if mode == 'expire':
        next(iter(app.state.sessions.values()))['pending']['expires_at'] = 0
    if mode == 'new':
        assert client.post('/api/chat', json={'message': 'Другой вопрос'}).status_code == 200
    else:
        result = client.post('/api/chat/confirm', json={'pending_id': pending['id'], 'approve': mode != 'reject'})
        assert result.status_code == (409 if mode == 'expire' else 200)
        if mode == 'reject':
            assert 'отклонил' in fake.received[-1][0][-1]['content']
    assert read(client, app, settings)[1][3] == ('Готово' if mode == 'stale' else 'Новый')


def test_errors_and_limits(setup):
    app, client, settings = setup
    assert client.post('/api/chat/confirm', json={'pending_id': 'unknown', 'approve': True}).status_code == 404
    fake = install(app, answer(call('write_range', {**common(settings), 'at': 'A1', 'rows': [[1]]})), answer(text='Ошибка'), LLMError('secret'))
    result = client.post('/api/chat', json={'message': 'Измени'}).json()
    assert result['pending_confirmation'] is None and 'error' in fake.received[1][0][-1]['content']
    result = client.post('/api/chat', json={'message': 'Привет'})
    assert result.status_code == 503 and 'secret' not in result.text
    assert client.post('/api/chat', json={'message': 'x' * 1001}).status_code in (400, 422)
    app.state.agent.settings = replace(settings, demo_mode=True, demo_max_messages=1)
    assert client.post('/api/chat', json={'message': 'x'}).status_code == 429


@pytest.mark.parametrize('change', [{'at': 'A1'}, {'path': 'elsewhere.xlsx'}, {'rows': [['=1+1']]}])
def test_invalid_writes(setup, change):
    app, client, settings = setup
    args = {**common(settings), 'at': 'A2', 'rows': [[1]]} | change
    fake = install(app, answer(call('write_range', args)), answer(text='Нельзя'))
    result = client.post('/api/chat', json={'message': 'Измени'}).json()
    assert result['pending_confirmation'] is None
    assert 'error' in fake.received[1][0][-1]['content']
    assert read(client, app, settings)[:4] == [HEADERS, *SEED_ROWS]


def test_multiple_writes_and_replay(setup):
    app, client, settings = setup
    base = common(settings)
    fake = install(app, answer(call('write_range', {**base, 'at': 'D2', 'rows': [['Готово']]}, 'a'), call('write_range', {**base, 'at': 'D3', 'rows': [['Новый']]}, 'b')), answer(text='Готово'))
    first = client.post('/api/chat', json={'message': 'Измени оба'}).json()['pending_confirmation']['id']
    assert client.post('/api/chat/confirm', json={'pending_id': 'wrong', 'approve': True}).status_code == 409
    second = client.post('/api/chat/confirm', json={'pending_id': first, 'approve': True}).json()['pending_confirmation']['id']
    assert client.post('/api/chat/confirm', json={'pending_id': first, 'approve': True}).status_code == 409
    assert client.post('/api/chat/confirm', json={'pending_id': second, 'approve': True}).status_code == 200
    assert client.post('/api/chat/confirm', json={'pending_id': second, 'approve': True}).status_code == 409
    assert [m['tool_call_id'] for m in fake.received[-1][0] if m['role'] == 'tool'] == ['a', 'b']


def test_mcp_error_and_max_steps(setup):
    app, client, settings = setup
    app.state.agent.settings = replace(settings, max_steps=2)
    args = {**common(settings), 'sheet': 'несуществующий', 'range': 'A1'}
    fake = install(app, answer(call('read_range', args, 'a')), answer(call('read_range', args, 'b')))
    result = client.post('/api/chat', json={'message': 'Прочитай'}).json()
    assert 'число шагов' in result['reply'] and result['pending_confirmation'] is None
    assert len(result['tool_calls']) == 2 and not result['tool_calls'][0]['ok']
    assert fake.received[1][0][-1]['content']


@pytest.mark.parametrize('text', ['Заявка не найдена', 'Опишите проблему'])
def test_no_change_responses(setup, text):
    app, client, settings = setup
    install(app, answer(text=text))
    response = client.post('/api/chat', json={'message': 'Вопрос'}).json()
    assert response['reply'] == text and response['pending_confirmation'] is None
    assert read(client, app, settings)[:4] == [HEADERS, *SEED_ROWS]


def test_session_isolation(setup):
    app, client, settings = setup
    install(app, answer(call('write_range', {**common(settings), 'at': 'D2', 'rows': [['Готово']]})))
    pending = client.post('/api/chat', json={'message': 'Измени'}).json()['pending_confirmation']
    client.cookies.clear()
    assert client.post('/api/chat/confirm', json={'pending_id': pending['id'], 'approve': True}).status_code == 404


@pytest.mark.skipif(os.getenv('RUN_LLM_TESTS') != '1', reason='RUN_LLM_TESTS не включён')
def test_live(setup):
    app, client, settings = setup
    result = client.post('/api/chat', json={'message': 'Покажи все заявки со статусом "В работе"'})
    assert result.status_code == 200
    data = result.json()
    assert data['reply'] and any(x['tool'] == 'read_range' and x['ok'] for x in data['tool_calls'])
