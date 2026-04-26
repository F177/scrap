"""
Live streaming test for Qwen3.5 — watch the model think and respond in real time.
Run:  python test_ollama_stream.py
"""
import sys, os, json, time
os.environ.setdefault('DATABASE_URL', 'sqlite:///./data/companies_local.db')

import requests
from src import config

MODEL = config.OLLAMA_MODEL
HOST  = config.OLLAMA_HOST.rstrip('/')

CYAN   = '\033[96m'
YELLOW = '\033[93m'
GREEN  = '\033[92m'
GREY   = '\033[90m'
BOLD   = '\033[1m'
RESET  = '\033[0m'

DEMOS = [
    {
        'label': 'Industry Classification — SAP SE',
        'think': False,
        'format': 'json',
        'prompt': (
            'You are a company classifier. Output JSON only.\n'
            '{{"industry": "<specific>", "sector": "<broad>"}}\n'
            'Industries: Automotive, Software, Pharmaceuticals, Real Estate, Banking, '
            'Retail, Manufacturing, Logistics, Energy, Telecom, Media, Construction, '
            'Food, Insurance, Consulting\n'
            'Sectors: Technology, Financials, Healthcare, Consumer, Industrials, '
            'Energy, Materials, Utilities, Communication\n\n'
            'Company: SAP SE\n'
            'Hint: Enterprise software, ERP, cloud platform, 100k+ employees'
        ),
    },
    {
        'label': 'Financial Extraction — German annual report',
        'think': False,
        'format': 'json',
        'prompt': (
            'Extract numbers from this German annual report. Output JSON only.\n'
            'Keys (null if missing): revenue, operating_expenses, net_income, '
            'total_assets, equity, employees(int), year(int), confidence(0-1)\n'
            'All monetary values in EUR (convert TEUR×1000, Mio×1000000).\n\n'
            'Report:\n'
            'Jahresabschluss 2023 – Mustermann GmbH\n'
            'Umsatzerlöse                  5.234.567,00 EUR\n'
            'Betriebsausgaben              3.890.123,00 EUR\n'
            'Jahresüberschuss                450.000,00 EUR\n'
            'Bilanzsumme                  12.500.000,00 EUR\n'
            'Eigenkapital                  4.200.000,00 EUR\n'
            'Mitarbeiter: 87'
        ),
    },
    {
        'label': 'Description Summary — Siemens AG',
        'think': False,
        'format': None,
        'prompt': (
            'Summarize in 2 sentences what this company does. Be factual. No filler phrases.\n\n'
            'Company: Siemens AG\n'
            'Source text: Siemens is a global technology company with core activities in '
            'automation, digitalization and electrification. The company operates across '
            'infrastructure, transport, healthcare, and industry sectors in over 200 countries. '
            'Revenue of €77.8 billion, 320,000 employees worldwide.'
        ),
    },
]


def stream(prompt: str, think: bool, fmt: str | None, label: str):
    print(f'\n{BOLD}{"-" * 60}{RESET}')
    print(f'{BOLD}{label}{RESET}')
    print(f'{GREY}model={MODEL}  think={think}  format={fmt or "text"}{RESET}')
    print(f'{"-" * 60}{RESET}')

    payload = {
        'model': MODEL,
        'prompt': prompt,
        'stream': True,
        'keep_alive': -1,
        'think': think,
        'options': {'temperature': 0.0, 'num_predict': 400, 'num_ctx': 4096},
    }
    if fmt:
        payload['format'] = fmt

    try:
        resp = requests.post(f'{HOST}/api/generate', json=payload,
                             stream=True, timeout=120)
        resp.raise_for_status()
    except Exception as e:
        print(f'\033[91mOllama error: {e}\033[0m')
        return

    thinking_started = False
    response_started = False
    full_response = ''
    start = time.time()

    for line in resp.iter_lines():
        if not line:
            continue
        try:
            chunk = json.loads(line)
        except json.JSONDecodeError:
            continue

        # Thinking tokens (Qwen3.5 sends these separately)
        thinking_token = chunk.get('thinking', '')
        if thinking_token:
            if not thinking_started:
                print(f'{YELLOW}[thinking]{RESET}', end=' ', flush=True)
                thinking_started = True
            print(f'{GREY}{thinking_token}{RESET}', end='', flush=True)

        # Response tokens
        token = chunk.get('response', '')
        if token:
            if not response_started:
                if thinking_started:
                    print()  # newline after thinking block
                print(f'{CYAN}[response]{RESET}', end=' ', flush=True)
                response_started = True
            print(f'{GREEN}{token}{RESET}', end='', flush=True)
            full_response += token

        if chunk.get('done'):
            elapsed = time.time() - start
            tps = chunk.get('eval_count', 0) / max(chunk.get('eval_duration', 1), 1) * 1e9
            print(f'\n{GREY}({elapsed:.1f}s  {tps:.0f} tok/s){RESET}')
            break


def main():
    print(f'{BOLD}Qwen3.5 Live Stream Test{RESET}')
    print(f'Host: {HOST}   Model: {MODEL}')

    # Check Ollama is up
    try:
        requests.get(f'{HOST}/api/tags', timeout=5).raise_for_status()
        print(f'{GREEN}Ollama is running{RESET}')
    except Exception:
        print('\033[91mOllama not reachable at ' + HOST + '\033[0m')
        sys.exit(1)

    for demo in DEMOS:
        stream(demo['prompt'], demo['think'], demo['format'], demo['label'])

    print(f'\n{BOLD}Done.{RESET}\n')


if __name__ == '__main__':
    main()
