FROM python:3.14-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# Montserrat is for report cards. The other fonts write names it can't, like Cyrillic and Chinese ones.
RUN apt-get update && apt-get install -y --no-install-recommends fonts-montserrat fonts-dejavu-core fonts-wqy-microhei && rm -rf /var/lib/apt/lists/*
# Reads replays: https://github.com/nickbabcock/rrrocket. The build stops if the download isn't exactly this file.
RUN python -c "import hashlib, io, tarfile, urllib.request as u; v = 'rrrocket-0.11.9-x86_64-unknown-linux-musl'; \
d = u.urlopen(f'https://github.com/nickbabcock/rrrocket/releases/download/v0.11.9/{v}.tar.gz').read(); \
assert hashlib.sha256(d).hexdigest() == '1ffb74eacf9ad3d3a2ddf02faa9cb9766182098a3a92404565460dde0860e203'; \
b = tarfile.open(fileobj=io.BytesIO(d)).extractfile(f'{v}/rrrocket').read(); open('/usr/local/bin/rrrocket', 'wb').write(b)" \
 && chmod 755 /usr/local/bin/rrrocket && rrrocket --help > /dev/null
COPY inhouse inhouse
# The last one stops each thread from holding on to memory of its own.
ENV HOST=0.0.0.0 PORT=8080 DATA_DIR=/data PYTHONUNBUFFERED=1 MALLOC_ARENA_MAX=2
CMD ["python", "-m", "inhouse"]
