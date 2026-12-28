import sys
from urllib.parse import urljoin, urldefrag, urlparse

import requests
from bs4 import BeautifulSoup


def normaliser(url):
    url = urldefrag(url)[0]
    if url.endswith("/index.html"):
        url = url[:-len("index.html")]
    if urlparse(url).path == "":
        url += "/"
    return url


def crawl(start_url, max_pages=30):
    host = urlparse(start_url).netloc
    a_visiter, vues, pages = [normaliser(start_url)], set(), []

    while a_visiter and len(pages) < max_pages:
        url = a_visiter.pop(0)
        if url in vues:
            continue
        vues.add(url)

        try:
            r = requests.get(url, timeout=60, allow_redirects=False)
        except requests.RequestException as e:
            print("Erreur :", url, e)
            continue

        if r.is_redirect:
            cible = normaliser(urljoin(url, r.headers["Location"]))
            if urlparse(cible).netloc == host:
                a_visiter.append(cible)
            continue
        if r.status_code != 200 or "text/html" not in r.headers.get("Content-Type", ""):
            continue

        soup = BeautifulSoup(r.content, "html.parser")

        for a in soup.find_all("a", href=True):
            lien = normaliser(urljoin(url, a["href"]))
            if urlparse(lien).scheme in ("http", "https") and urlparse(lien).netloc == host:
                a_visiter.append(lien)

        titre = soup.title.get_text(strip=True) if soup.title else url
        for balise in soup(["script", "style", "nav", "footer", "head"]):
            balise.decompose()

        pages.append({"url": url, "title": titre,
                      "text": soup.get_text(" ", strip=True)})

    return pages


if __name__ == "__main__":
    for page in crawl(sys.argv[1]):
        print(page["url"], "|", page["title"])
        print(page["text"], "\n")