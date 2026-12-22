# Analiza produktów w raportach SEC

W [Swagger UI](http://127.0.0.1:8000/docs) wybierz `POST /api/company/{ticker}/products/analysis`. Przykładowe wywołanie w PowerShellu

```powershell
$wynik = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/api/company/TSLA/products/analysis?compare_previous=true'
$wynik.products | Select-Object name, kind, evidence_score, mention_count, source_id
$wynik.comparison
```

`products` zawiera wszystkie zaakceptowane pozycje, a `variants` zawiera warianty potwierdzone w wyliczeniach. Każdy `source_id` wskazuje cytat w `sources`. Do modelu przygotowującego ogólne podsumowanie spółki trafia najwyżej sześć pozycji i po dwa warianty. Pole `products_partial` sygnalizuje, że część zapytań ekstrakcji lub weryfikacji zakończyła się błędem. Wartość `false` nie gwarantuje odnalezienia całej oferty.

`evidence_score` to pomocnicza ocena dowodu. Cytat po weryfikacji daje 30 punktów. Sekcja produktowa lub zgodność nazwy z nagłówkiem dodaje 20, język oferty 20, obecność na liście 15 i dodatkowa wzmianka 15. Wynik nie określa prawdopodobieństwa poprawności. `mention_count` zlicza cytat oraz inne unikalne zdania z nazwą w przeszukiwanych fragmentach.

Opcjonalne `compare_previous=true` uruchamia również analizę poprzedniego raportu rocznego. Pola `in_both`, `current_only` i `previous_only` porównują znormalizowane nazwy. Zmiana nazwy lub pominięcie przez model może prowadzić do różnicy. Sam brak wzmianki nie dowodzi wycofania produktu. Gdy porównanie jest wyłączone albo brak dwóch pełnych, niepustych wyników rocznych, `comparison` ma wartość `null`.

## Długie raporty i czas analizy

Parser przegląda cały dokument lokalnie. Do Ollamy trafiają wybrane fragmenty opisu działalności oraz powiązanych sekcji, tabel i list. Długość katalogu produktów ma więc większe znaczenie dla liczby zapytań niż sama liczba stron. W pierwszym pomiarze pozostaw `compare_previous=false`, żeby mierzyć jeden raport.

Analiza produktów dzieli tekst na fragmenty do 1800 znaków. Podział używany przez indeks tematyczny pozostaje bez zmian. Backend łączy do pięciu fragmentów w jednym zapytaniu i sprawdza rozmiar danych po zapisaniu ich w JSON. Jeśli dołączenie kolejnego fragmentu przekroczyłoby 5600 znaków, trafia on w całości do następnego zapytania.

Model może zwrócić do dziewięciu osobnych opisów. W rozbudowanych katalogach najpierw wyszukuje nazwy. Jeśli jedno zdanie zawiera co najmniej cztery pełne nazwy, backend przekazuje do 16 nazw naraz. Model może zwrócić jeden opis dla kilku produktów o tym samym zastosowaniu, rodzaju i cytacie. Backend sprawdza każdą nazwę w tekście źródłowym. Po błędzie formatu grupy ponawia ekstrakcję w partiach do pięciu osobnych opisów.

Nazwy dostawców i lokalizacje fabryk mogą przypominać katalog. Sekcje produkcji i marketingu bez oznak oferty trafiają do zwykłej analizy. Fragmenty dotyczące surowców i dostawców bez informacji o bezpośredniej sprzedaży nie wymagają zapytania do modelu. Nadal mogą posłużyć do sprawdzenia innych wzmianek o produkcie.

Przed wywołaniem modelu backend odfiltrowuje m.in. listy funkcji platformy, opisy zakupów i sekcje o kulturze firmy, jeśli brakuje w nich oznak oferty. Przy ponownej analizie pominiętych nazw z list łączy kilka fragmentów w jedno zapytanie. Reguły są heurystyczne i mogą pominąć ofertę opisaną w nietypowy sposób.

Przed weryfikacją backend usuwa identyczne propozycje oraz odrzuca m.in. zapowiedzi przyszłego rozszerzenia dostępu. Model weryfikuje do 14 propozycji jednocześnie. Identyczny cytat z tego samego fragmentu otrzymuje raz, a kolejne pozycje odwołują się do niego przez `quote_from_id`. Każdy produkt wymaga osobnego zatwierdzenia. W odpowiedzi API każdy zachowuje pełny cytat. Jeśli dane przekraczają 6000 znaków, backend przenosi całe pozycje do kolejnego zapytania. Limity znaków to przybliżenie, a model ma kontekst 4096 tokenów.

Żeby znaleźć wolny etap, podczas analizy uruchom w katalogu projektu

```powershell
docker compose logs -f backend
```

Backend ostrzega o wywołaniach trwających co najmniej 30 sekund oraz o przekroczeniu limitu czasu. Pole `stage` rozróżnia wyszukanie nazw (`ProductNames`), ekstrakcję (`ProductCandidates`) i weryfikację (`VerifiedProducts`). Dla zakończonych wywołań sprawdź czas całkowity `elapsed`, czas ładowania `load` i liczby tokenów wejścia i wyjścia. Po przekroczeniu limitu Ollama nie zwraca statystyk, więc log zawiera liczbę znaków wiadomości `input_chars`. Treść raportu nie trafia do tego logu.

Po błędzie HTTP 504 ponów to samo żądanie bez restartowania backendu. Proces przechowuje ukończone etapy dla maksymalnie czterech przerwanych raportów. Wznawianie dotyczy identycznych danych wejściowych, w tym zdań, cytatów i identyfikatorów. Etap, który przekroczył limit, uruchomi się ponownie. Backend nie zapisuje przerwanego raportu jako kompletnego. Zmiana procesu, restart lub usunięcie najstarszych wpisów z pamięci może wymagać ponownego wykonania pracy.

### Tryb szybki i ponowne użycie wyników

Przy `fast=true` model zbiera najpierw same nazwy, a backend szuka ich w zdaniach, odrzuca m.in. formaty plików i nazwy kanałów dystrybucji oraz wybiera po jednym cytacie na znormalizowaną nazwę. Model weryfikuje i opisuje do 12 propozycji naraz. Po osiągnięciu limitu 48 nazw w jednej partii backend przechodzi do analizy szczegółowej. Tryb szybki może pominąć warianty i zwrócić więcej nazw podobnych lub ogólnych. Nie ustala warunków dostępności. Do analizy szczegółowej pozostaw domyślne `fast=false`.

PostgreSQL przechowuje pełne wyniki osobno dla obu trybów, raportów, konfiguracji modeli i wersji algorytmu. Restart kontenera zachowuje te dane. Odpowiedź częściowa lub błąd nie zastępuje udanej analizy. Parametr `force_refresh=true` ponawia obliczenia z przygotowanego dokumentu. Przy `compare_previous=true` te same opcje dotyczą także drugiego raportu.

Do porównań używaj tego samego raportu i rozgrzanego modelu. Czas obsługi backend zwraca w nagłówku `X-Response-Time`.

```powershell
$url = 'http://127.0.0.1:8000/api/company/NVDA/products/analysis'
foreach ($tryb in 'false','true') {
    $r = Invoke-WebRequest -Method Post -Uri "${url}?fast=$tryb&force_refresh=true"
    $r.Headers['X-Response-Time']
    ($r.Content | ConvertFrom-Json).products.name
}
```

## Opcjonalne wyszukiwanie semantyczne

Po uruchomieniu profilu `local-llm` pobierz model poleceniem `docker compose exec -T ollama ollama pull all-minilm`. Ustaw `OLLAMA_EMBED_MODEL=all-minilm` w lokalnej konfiguracji Compose i odtwórz usługę backendu poleceniem `docker compose up -d backend`. Pusta wartość wyłącza tę opcję. Wyszukiwanie wektorowe dodaje do trzech pominiętych fragmentów. Przy niedostępności modelu wektorowego pozostaje wybór regułowy.
