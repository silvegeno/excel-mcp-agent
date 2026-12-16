import json
import secrets
import time

from app.guards import READ_TOOLS, WRITE_TOOLS, range_bounds, tools_for_llm, validate_write
from app.prompts import build_system_prompt


class MCPUnavailable(Exception):
    pass


class Agent:
    def __init__(self, mcp, log, settings, llm):
        self.mcp, self.log, self.settings, self.llm = mcp, log, settings, llm

    async def call(self, sid, name, args, entries):
        result = await self.mcp.call(name, args)
        entries.append(self.log.record(sid, result, name, args))
        return result

    @staticmethod
    def tool_message(session, call, content):
        session['messages'].append({'role': 'tool', 'tool_call_id': call['id'], 'content': content[:4000]})

    @classmethod
    def close_unanswered(cls, session):
        messages = session.get('messages', [])
        for index in range(len(messages) - 1, -1, -1):
            message = messages[index]
            if message.get('role') == 'assistant' and message.get('tool_calls'):
                answered = {item.get('tool_call_id') for item in messages[index + 1:] if item.get('role') == 'tool'}
                for call in message['tool_calls']:
                    if call['id'] not in answered:
                        cls.tool_message(session, call, 'операция прервана из-за ошибки')
                break

    @staticmethod
    def read_args(tool, args):
        if tool == 'clear_range':
            area = args['range']
        else:
            r, c, _, _ = range_bounds(args['at'])
            rows = args['rows']
            area = f"{chr(64+c)}{r}:{chr(64+c+max(map(len, rows))-1)}{r+len(rows)-1}"
        return {'path': args['path'], 'sheet': args['sheet'], 'range': area}

    async def snapshot(self, sid, tool, args, entries):
        result = await self.call(sid, 'read_range', self.read_args(tool, args), entries)
        if not result.ok:
            raise MCPUnavailable(result.error or 'Ошибка чтения MCP')
        data = result.structured
        values = data.get('values') if isinstance(data, dict) else None
        if not isinstance(values, list):
            raise MCPUnavailable('Некорректный ответ MCP')
        return values

    def preview(self, tool, args, values):
        r, c, r2, _ = range_bounds(self.read_args(tool, args)['range'])
        if tool == 'clear_range':
            return [f'будут очищены строки {r}–{r2}']
        lines = []
        for i, row in enumerate(args['rows']):
            for j, value in enumerate(row):
                old = values[i][j] if i < len(values) and j < len(values[i]) else None
                lines.append(f'{chr(64+c+j)}{r+i}: «{old if old is not None else ""}» → «{value if value is not None else ""}»')
        return lines

    @staticmethod
    def public(pending):
        return {key: pending[key] for key in ('id', 'tool', 'args', 'summary', 'preview')} | {'expires_in': max(0, int(pending['expires_at'] - time.time()))}

    async def process(self, sid, session, calls, entries):
        for index, call in enumerate(calls):
            name = call.get('function', {}).get('name')
            try:
                raw = call['function']['arguments']
                args = json.loads(raw) if isinstance(raw, str) else raw
                if not isinstance(args, dict):
                    raise ValueError()
            except (ValueError, KeyError, TypeError):
                self.tool_message(session, call, '{"error": "некорректные аргументы"}')
                continue
            if isinstance(args, dict) and not args.get('path'):
                args = {**args, 'path': str(self.settings.excel_path)}
            if name in READ_TOOLS:
                res = await self.call(sid, name, args, entries)
                self.tool_message(session, call, res.text if res.ok else (res.error or 'ошибка MCP'))
            elif name in WRITE_TOOLS:
                error = validate_write(name, args, self.settings.excel_path)
                if error:
                    self.tool_message(session, call, json.dumps({'error': error}, ensure_ascii=False))
                    continue
                values = await self.snapshot(sid, name, args, entries)
                preview = self.preview(name, args, values)
                now = time.time()
                session['pending'] = {'id': secrets.token_urlsafe(16), 'tool': name, 'args': args, 'summary': '; '.join(preview), 'preview': preview, 'base_values': values, 'created_at': now, 'expires_at': now + 300, 'call': call}
                session['rest_calls'] = calls[index+1:]
                return True
            else:
                self.tool_message(session, call, 'инструмент недоступен')
        return False

    async def run(self, sid, session, entries):
        while session['steps'] < self.settings.max_steps:
            message = await self.llm.complete([{'role': 'system', 'content': build_system_prompt(self.settings.excel_path)}] + session['messages'], tools_for_llm(self.mcp.tools))
            session['steps'] += 1
            assistant = {'role': 'assistant', 'content': message.get('content')}
            calls = message.get('tool_calls') or []
            if calls:
                assistant['tool_calls'] = calls
            session['messages'].append(assistant)
            if not calls:
                return {'reply': assistant['content'] or '', 'tool_calls': entries, 'pending_confirmation': None}
            if await self.process(sid, session, calls, entries):
                pending = session['pending']
                return {'reply': 'Собираюсь изменить: ' + pending['summary'] + '. Подтвердить?', 'tool_calls': entries, 'pending_confirmation': self.public(pending)}
        session['pending'] = None
        return {'reply': 'Не смог выполнить запрос за отведённое число шагов.', 'tool_calls': entries, 'pending_confirmation': None}

    async def chat(self, session_id, session, message):
        session.setdefault('messages', [])
        if session.get('pending'):
            for call in [session['pending']['call'], *session.get('rest_calls', [])]:
                self.tool_message(session, call, 'изменение отменено: пользователь задал новый вопрос')
            session['pending'] = None
            session['rest_calls'] = []
        session['messages_count'] += 1
        if self.settings.demo_mode and session['messages_count'] > self.settings.demo_max_messages:
            raise ValueError('demo_limit')
        session['steps'] = 0
        # Drop whole turns so tool call/result groups remain valid.
        while len(session['messages']) > 38:
            session['messages'].pop(0)
            while session['messages'] and session['messages'][0]['role'] != 'user':
                session['messages'].pop(0)
        session['messages'].append({'role': 'user', 'content': message})
        return await self.run(session_id, session, [])

    async def confirm(self, session_id, session, pending_id, approve):
        pending = session.get('pending')
        if not pending:
            if pending_id in session.get('used_pending', set()):
                raise ValueError('pending_mismatch')
            raise LookupError('pending_not_found')
        if pending['id'] != pending_id:
            raise ValueError('pending_mismatch')
        if time.time() >= pending['expires_at']:
            session['pending'] = None
            for call in [pending['call'], *session.get('rest_calls', [])]:
                self.tool_message(session, call, 'срок подтверждения истёк')
            session['rest_calls'] = []
            raise ValueError('pending_expired')
        entries = []
        if approve:
            async with self.mcp.transaction():
                error = validate_write(pending['tool'], pending['args'], self.settings.excel_path)
                values = await self.snapshot(session_id, pending['tool'], pending['args'], entries)
                if error:
                    content = error
                elif values != pending['base_values']:
                    content = 'данные в файле изменились, перечитай и предложи заново'
                else:
                    result = await self.call(session_id, pending['tool'], pending['args'], entries)
                    content = result.text if result.ok else (result.error or 'ошибка MCP')
        else:
            content = '{"error": "пользователь отклонил изменение"}'
        self.tool_message(session, pending['call'], content)
        session.setdefault('used_pending', set()).add(pending_id)
        session['pending'] = None
        rest, session['rest_calls'] = session.get('rest_calls', []), []
        if await self.process(session_id, session, rest, entries):
            pending = session['pending']
            return {'reply': 'Собираюсь изменить: ' + pending['summary'] + '. Подтвердить?', 'tool_calls': entries, 'pending_confirmation': self.public(pending)}
        return await self.run(session_id, session, entries)
