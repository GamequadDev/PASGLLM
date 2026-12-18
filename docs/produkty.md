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

## Opcjonalne wyszukiwanie semantyczne

Po uruchomieniu profilu `local-llm` pobierz model poleceniem `docker compose exec -T ollama ollama pull all-minilm`. Ustaw `OLLAMA_EMBED_MODEL=all-minilm` w lokalnej konfiguracji Compose i odtwórz usługę backendu poleceniem `docker compose up -d backend`. Pusta wartość wyłącza tę opcję. Wyszukiwanie wektorowe dodaje do trzech pominiętych fragmentów. Przy niedostępności modelu wektorowego pozostaje wybór regułowy.
