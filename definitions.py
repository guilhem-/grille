"""LLM-powered crossword definition generator (OpenAI-compatible API)."""

import json
import os
import re
import sys
import urllib.request
import urllib.error


def load_env(env_path: str = '.env'):
    """Load variables from a .env file into os.environ (if not already set)."""
    if not os.path.exists(env_path):
        return
    with open(env_path, 'r') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            key, _, value = line.partition('=')
            key, value = key.strip(), value.strip()
            if key and key not in os.environ:
                os.environ[key] = value


def generate_definitions(words: list[str], model: str, api_key: str,
                         base_url: str | None = None,
                         reasoning_effort: str = 'medium') -> dict[str, str]:
    """Generate short crossword-style definitions for each word via an LLM.

    Uses the OpenAI Chat Completions API.
    Returns {WORD: definition} for each word.
    """
    url = (base_url.rstrip('/') if base_url
           else 'https://api.openai.com') + '/v1/chat/completions'

    word_list = ', '.join(words)
    prompt = (
        "Tu es un auteur de mots croisés français, spirituel et concis.\n"
        "Pour chaque mot ci-dessous, donne une définition courte et drôle, "
        "comme dans une vraie grille de mots croisés de qualité.\n"
        "Réponds UNIQUEMENT en JSON valide : {\"MOT\": \"définition\", ...}\n"
        "Pas de markdown, pas de commentaire, juste le JSON.\n\n"
        f"Mots : {word_list}"
    )

    body_dict = {
        'model': model,
        'messages': [{'role': 'user', 'content': prompt}],
    }
    # reasoning_effort is only supported by reasoning models (o1, o3, etc.)
    if reasoning_effort and reasoning_effort != 'none':
        model_lower = model.lower()
        if any(tag in model_lower for tag in ('o1', 'o3', 'o4')):
            body_dict['reasoning_effort'] = reasoning_effort

    body = json.dumps(body_dict).encode()

    headers = {
        'Content-Type': 'application/json',
        'Authorization': f'Bearer {api_key}',
    }

    req = urllib.request.Request(url, data=body, headers=headers, method='POST')

    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            data = json.loads(resp.read())
    except urllib.error.HTTPError as e:
        err_body = e.read().decode(errors='replace')
        print(f'Erreur LLM ({e.code}): {err_body}', file=sys.stderr)
        return {w: '(pas de définition)' for w in words}
    except Exception as e:
        print(f'Erreur LLM: {e}', file=sys.stderr)
        return {w: '(pas de définition)' for w in words}

    # Extract text from OpenAI response
    text = ''
    try:
        text = data['choices'][0]['message']['content']
    except (KeyError, IndexError):
        print(f'Erreur: réponse LLM inattendue: {json.dumps(data)[:300]}',
              file=sys.stderr)
        return {w: '(pas de définition)' for w in words}

    # Parse JSON, stripping markdown fences if present
    text = text.strip()
    text = re.sub(r'^```(?:json)?\s*', '', text)
    text = re.sub(r'\s*```$', '', text)

    try:
        definitions = json.loads(text)
    except json.JSONDecodeError:
        print(f'Erreur: réponse LLM non-JSON: {text[:200]}', file=sys.stderr)
        return {w: '(pas de définition)' for w in words}

    # Ensure every word has a definition
    result = {}
    for w in words:
        result[w] = definitions.get(w, definitions.get(w.upper(),
                     definitions.get(w.lower(), '(pas de définition)')))

    return result
