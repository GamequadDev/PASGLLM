# Analiza konkurencji i zależności

W [Swaggerze](http://127.0.0.1:8000/docs) użyj tickera spółki, np. `NVDA`. Każdy z poniższych adresów zaczyna się od `/api`.

| Metoda i ścieżka | Zastosowanie |
|---|---|
| `POST /company/{ticker}/competitors/analysis` | Wyszukanie konkurentów w ostatnim raporcie. Opcjonalne `include_inferred=true` dołącza podobne spółki. |
| `POST /company/{ticker}/dependencies/analysis` | Dostawcy, klienci, partnerzy, produkcja, licencje, udziały i dystrybucja. |
| `GET /company/{ticker}/relations` | Odczyt przychodzących i wychodzących relacji z Neo4j, także z raportów innych spółek. |
| `POST /company/{ticker}/analysis` | Bez `include` działa dotychczasowe podsumowanie. Z `include` odpowiedź zawiera wyłącznie wybrane sekcje. |
| `GET /scenario2/connections` | Ścieżki do sześciu krawędzi. Powtórz parametr `tickers` dla każdej spółki. |

## Przykład w PowerShellu

```powershell
$api = 'http://127.0.0.1:8000/api'
$raport = Invoke-RestMethod -Method Post -Uri "$api/company/NVDA/analysis?include=products,competitors,dependencies&include_inferred=true&fast=true"
$raport.products.products | Select-Object name, description
$raport.competitors.relations | Select-Object target, target_name, evidence_type, segments
$raport.dependencies.relations | Select-Object source, relation_type, target, source_quote

$relacje = Invoke-RestMethod "$api/company/NVDA/relations"
$relacje.relations | Select-Object source, target, relation_type, reported_by, filing_date

$sciezki = Invoke-RestMethod "$api/scenario2/connections?tickers=ASML&tickers=NVDA&directed=true&relation_type=SUPPLIES"
$sciezki.connections_analysis
```

W `include` można łączyć `products`, `competitors`, `dependencies`, `news` i `market`. Nieznany zakres zwraca HTTP 422. Samo `include=competitors,dependencies` pomija analizę produktów i wiadomości. W [analizie produktów](produkty.md) opisano działanie `fast`.

## Jak czytać wynik

- `EXPLICIT` oznacza dopasowanie angielskiego wzorca do zdania lub wyliczenia w raporcie SEC. Zawsze sprawdź `source_quote`, adres `source_url`, datę `filing_date` i emitenta `reported_by`. Przy wyliczeniu cytat łączy wprowadzenie z właściwą pozycją listy. Nazwy i aliasy pochodzą z katalogu spółek w grafie i słownika skrótów. Poza katalogiem mogą występować dalsi kontrahenci. Reguły mogą błędnie przypisać rolę lub pominąć nietypowe sformułowanie. Pusta lista oznacza brak dopasowań.
- `INFERRED` wskazuje potencjalnych konkurentów. Backend korzysta z istniejącego indeksu wektorowego, wspólnych segmentów oraz zgodności sektora lub kodu SIC. Wymaga raportów zindeksowanych tym samym modelem. Zwraca maksymalnie pięć sugestii wraz z fragmentami obu raportów. `similarity` to podobieństwo kosinusowe, które nie określa prawdopodobieństwa konkurencji. Sugestie mogą pochodzić ze starszego indeksu i nie trafiają do grafu jako potwierdzone fakty. W razie potrzeby odśwież indeks przez `POST /api/topic/index`.
- `MANUAL` oznacza relacje zapisane wcześniej poza analizą SEC. Mogą mieć polskie etykiety, np. `DOSTAWCA` i `KONKURENT`. Analiza zachowuje je, nawet gdy dodatkowy cytat potwierdza podobną relację.

Kierunek biegnie od `source` do `target`. Dostawca wskazuje odbiorcę (`SUPPLIES`), producent zleceniodawcę (`MANUFACTURES_FOR`), licencjodawca licencjobiorcę (`LICENSES_TO`), inwestor spółkę (`INVESTS_IN`, `OWNS`), a dystrybutor firmę, której produkty rozprowadza (`DISTRIBUTES_FOR`). Konkurencja (`COMPETES_WITH`) i współpraca (`PARTNERS_WITH`) działają w obie strony. Przy `directed=true` kolejność tickerów ma znaczenie dla relacji kierunkowych. Filtr `relation_type` dotyczy wyszukiwania ścieżki. Pole `graph` pokazuje także pozostałe krawędzie między zwróconymi węzłami.

## Przechowywanie danych

Po pobraniu raportu backend jednokrotnie przetwarza HTML i zapisuje w PostgreSQL fragmenty dla produktów, indeksu tematycznego i relacji. Widok relacji uwzględnia także sekcje ryzyka. Tabela `latest_filings` przechowuje identyfikator ostatniego raportu przez pięć minut, a `filing_artifacts` rozdziela wyniki według numeru raportu, rodzaju i wersji analizy. Zmiana katalogu spółek powoduje ponowne dopasowanie nazw przy następnej analizie.

Osobne endpointy POST przyjmują `force_refresh=true`, aby ponowić analizę. Dane o raportach z SEC mogą być przechowywane w pamięci przez pięć minut. Każdy POST relacji aktualizuje tylko krawędzie SEC danego emitenta i zakresu. GET odczytuje graf bez pobierania raportu. W obrębie jednego procesu backend współdzieli pracę nad identycznymi żądaniami.
