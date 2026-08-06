from huggingface_hub import HfApi
import requests
import os

token = os.environ.get('HF_TOKEN', 'your_token_here')
api = HfApi(token=token)
repo_id = 'onerajsingh2321/solmates-job-backend'

try:
    info = api.space_info(repo_id)
    print(f'Space Status: {info.runtime.stage}')
    print(f'Hardware: {info.runtime.hardware}')
    print(f'Error: {info.runtime.error_message}')
    print('--------------------------')
    url = f'https://huggingface.co/api/spaces/{repo_id}/logs/build'
    response = requests.get(url, headers={'Authorization': f'Bearer {token}'}, stream=True, timeout=10)
    lines = []
    for line in response.iter_lines():
        if len(lines) > 30: break
        if line: lines.append(line.decode('utf-8'))
    print('Latest Build Logs:')
    for l in lines:
        print(l)
except Exception as e:
    print(f'Error: {e}')
