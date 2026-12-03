"""Download CC0-only candidate photographs from Wikimedia Commons.
These candidates still require manual rights/content review before use.
"""
import csv
import hashlib
import io
import time
from datetime import datetime, timezone
from html import unescape
from pathlib import Path
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

from PIL import Image, ImageOps
import json
import re

OUT = Path('eval/synth/photo_backgrounds_cc0')
OUT.mkdir(parents=True, exist_ok=True)
API = 'https://commons.wikimedia.org/w/api.php'
AGENT = 'AcademicOCRImageEval/1.0 (student research; Wikimedia Commons API)'
QUERIES = {
    "food": [
        "food haswbstatement:P275=Q6938433",
        "fruit haswbstatement:P275=Q6938433",
    ],
    "product": [
        "bottle haswbstatement:P275=Q6938433",
        "vase haswbstatement:P275=Q6938433",
    ],
    "street": [
        "street haswbstatement:P275=Q6938433",
        "road haswbstatement:P275=Q6938433",
    ],
    "cafe": [
        "coffee haswbstatement:P275=Q6938433",
        "cafe haswbstatement:P275=Q6938433",
    ],
}


def fetch(url, max_bytes=12_000_000):
    req = Request(url, headers={'User-Agent': AGENT})
    with urlopen(req, timeout=25) as response:
        raw = response.read(max_bytes + 1)
    if len(raw) > max_bytes:
        raise ValueError('응답 용량 제한 초과')
    return raw


def meta_value(info, key):
    return unescape(re.sub(r'<[^>]*>', '', info.get('extmetadata', {}).get(key, {}).get('value', ''))).strip()


def is_cc0(info):
    name = meta_value(info, 'LicenseShortName').upper().replace(' ', '')
    url = meta_value(info, 'LicenseUrl')
    parsed = urlparse(url)
    return (
        name in {'CC0', 'CC01.0'}
        and parsed.hostname == 'creativecommons.org'
        and bool(re.fullmatch(r'/publicdomain/zero/1\.0(?:/deed(?:\.[a-zA-Z-]+)?)?/?', parsed.path))
    )


def pages_for(query):
    params = {
        'action': 'query', 'generator': 'search', 'gsrsearch': query,
        'gsrnamespace': 6, 'gsrlimit': 50,
        'prop': 'imageinfo', 'iiprop': 'url|mime|size|extmetadata',
        'iiurlwidth': 1000, 'format': 'json', 'formatversion': 2,
    }
    data = json.loads(fetch(API + '?' + urlencode(params), max_bytes=4_000_000))
    if 'error' in data:
        raise RuntimeError(str(data['error']))
    return data.get('query', {}).get('pages', [])


def main():
    if (OUT / 'sources.csv').exists() or list(OUT.glob('*.jpg')):
        raise SystemExit('이미 수집된 CC0 후보가 있습니다. 확인 후 재실행하세요: ' + str(OUT))
    records = []
    seen_titles = set()
    seen_sha = set()
    for category, queries in QUERIES.items():
        count = 0
        for query in queries:
            try:
                pages = pages_for(query)
            except Exception as exc:
                print('검색 실패:', query, type(exc).__name__, str(exc)[:100])
                continue
            for page in pages:
                if count >= 6:
                    break
                info_list = page.get('imageinfo') or []
                if not info_list:
                    continue
                info = info_list[0]
                title = page.get('title', '')
                if title in seen_titles or not is_cc0(info):
                    continue
                if info.get('mime') not in ('image/jpeg', 'image/png', 'image/webp'):
                    continue
                thumb = info.get('thumburl')
                if not thumb:
                    continue
                try:
                    raw = fetch(thumb)
                    with Image.open(io.BytesIO(raw)) as source:
                        image = ImageOps.exif_transpose(source)
                        if min(image.size) < 400:
                            continue
                        image = image.convert('RGB')
                        image.thumbnail((1000, 1000))
                        buf = io.BytesIO()
                        image.save(buf, format='JPEG', quality=90)
                        content = buf.getvalue()
                    digest = hashlib.sha256(content).hexdigest()
                    if digest in seen_sha:
                        continue
                    filename = f'{category}_{count + 1:02d}.jpg'
                    (OUT / filename).write_bytes(content)
                except Exception as exc:
                    print('사진 제외:', title[:60], type(exc).__name__)
                    continue
                seen_titles.add(title)
                seen_sha.add(digest)
                count += 1
                records.append({
                    'file': filename, 'category': category, 'title': title,
                    'license': meta_value(info, 'LicenseShortName'),
                    'license_url': meta_value(info, 'LicenseUrl'),
                    'creator': meta_value(info, 'Artist'),
                    'description_page': info.get('descriptionurl', ''),
                    'download_url': thumb, 'sha256': digest,
                    'downloaded_utc': datetime.now(timezone.utc).isoformat(),
                    'manual_review': 'PENDING',
                })
                print(f'[{category}] {count}/6:', filename)
                time.sleep(0.2)
            if count >= 6:
                break
        print('유형별 확보:', category, count, '/6')

    out_csv = OUT / 'sources.csv'
    fields = ['file', 'category', 'title', 'license', 'license_url',
              'creator', 'description_page', 'download_url', 'sha256',
              'downloaded_utc', 'manual_review']
    with out_csv.open('w', newline='', encoding='utf-8-sig') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(records)
    print('CC0 후보 사진:', len(records), '| 목록:', out_csv)
    if len(records) < 20:
        print('주의: 목표 20~30장 미달. CC0 조건은 완화하지 마세요.')
    print('주의: 사진별 인물, 브랜드, 간판, 기존 문구 및 라이선스 페이지 확인 필요')


if __name__ == '__main__':
    main()
