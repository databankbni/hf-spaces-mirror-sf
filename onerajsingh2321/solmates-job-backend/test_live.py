import requests, json

r = requests.get(
    'https://ssingh221206-solmates-job-backend.hf.space/api/jobs/search?query=React%20Developer&location=Noida',
    timeout=115
)
data = r.json()

if isinstance(data, list):
    sources = set(j.get('source') for j in data)
    print(f'SUCCESS! Found {len(data)} jobs')
    print(f'Sources: {sources}')
    for j in data[:8]:
        print(f"  [{j['source']}] {j['title']} @ {j['company']} - {j['location']}")
else:
    print(f'FAILURE: {str(data)[:800]}')
