param(
    [Parameter(Mandatory = $true)]
    [string]$SpaceId,

    [string]$Token = $env:HF_TOKEN
)

if (-not $Token) {
    throw "Set HF_TOKEN or pass -Token with a Hugging Face write token."
}

python -m pip install -q huggingface_hub

$env:SPACE_ID = $SpaceId
$env:HF_TOKEN = $Token
$env:SPACE_FOLDER = $PSScriptRoot

@'
import os
from huggingface_hub import HfApi

space_id = os.environ["SPACE_ID"]
token = os.environ["HF_TOKEN"]
space_folder = os.environ["SPACE_FOLDER"]
api = HfApi(token=token)
api.create_repo(repo_id=space_id, repo_type="space", space_sdk="docker", exist_ok=True)
api.upload_folder(
    folder_path=space_folder,
    repo_id=space_id,
    repo_type="space",
    token=token,
)
print(f"Uploaded Docker Space: https://huggingface.co/spaces/{space_id}")
'@ | python -
