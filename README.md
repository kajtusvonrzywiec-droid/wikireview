## Licencja
Własny kod źródłowy WikiReview, wraz z testami i dokumentacją projektu, jest udostępniany na warunkach GNU Affero General Public License, wersja 3 lub (według wyboru odbiorcy) dowolna późniejsza wersja opublikowana przez Free Software Foundation (**AGPL-3.0-or-later**). Pełny tekst: [LICENSE](LICENSE). Wyjątki: dane pochodzące z gadżetów w `third_party/*.json` są na CC-BY-SA-4.0; zależności i treści Wikipedii zachowują własne licencje. Szczegóły: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

Dokumentacja API:
- https://www.mediawiki.org/wiki/Extension:FlaggedRevs
- https://www.mediawiki.org/wiki/API:Categorymembers
- https://www.mediawiki.org/wiki/API:Continue

## Struktura

`app.py` – lokalny serwer, klient API, SQLite i logika; `templates/index.html` – interfejs; `static/` – CSS i JS; `tests/` – testy. Własny kod: AGPL-3.0-or-later (plik LICENSE); wyodrębnione dane gadżetów: CC-BY-SA-4.0. Zob. THIRD_PARTY_NOTICES.md. Repozytorium będzie wskazane po publikacji.
