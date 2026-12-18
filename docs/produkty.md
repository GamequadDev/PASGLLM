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

Zwykłe zapytanie obejmuje do trzech fragmentów po 1250 znaków. W katalogach model najpierw wyszukuje nazwy. Jeśli w jednym zdaniu pojawiają się co najmniej cztery pełne nazwy, backend przekazuje do dziesięciu nazw naraz. Model może zwrócić jeden opis dla kilku produktów o tym samym zastosowaniu, rodzaju i cytacie. Backend sprawdza każdą nazwę w tekście źródłowym i nadaje jej osobny identyfikator. Przy skrótowych wyliczeniach bez pełnych nazw i przy błędzie formatu grupy backend korzysta z osobnych opisów w partiach do pięciu pozycji.

Nazwy dostawców i lokalizacje fabryk mogą przypominać katalog. Sekcje produkcji i marketingu bez oznak oferty trafiają do zwykłej analizy. Fragmenty dotyczące surowców i dostawców bez informacji o bezpośredniej sprzedaży nie wymagają zapytania do modelu. Nadal mogą posłużyć do sprawdzenia innych wzmianek o produkcie.

Weryfikacja obejmuje do ośmiu propozycji i przenosi całe pozycje do kolejnego zapytania, jeśli dane przekraczają 6000 znaków. To przybliżony budżet danych, niezależny od limitu 4096 tokenów kontekstu. Pojedynczy dowód pozostaje w całości. Pełny schemat JSON trafia do pola `format` w żądaniu Ollamy.

Żeby znaleźć wolny etap, podczas analizy uruchom w katalogu projektu

```powershell
docker compose logs -f backend
```

Backend ostrzega o wywołaniach trwających co najmniej 30 sekund oraz o przekroczeniu limitu czasu. Pole `stage` rozróżnia wyszukanie nazw (`ProductNames`), ekstrakcję (`ProductCandidates`) i weryfikację (`VerifiedProducts`). Dla zakończonych wywołań sprawdź czas całkowity `elapsed`, czas ładowania `load` i liczby tokenów wejścia i wyjścia. Po przekroczeniu limitu Ollama nie zwraca statystyk, więc log zawiera liczbę znaków wiadomości `input_chars`. Treść raportu nie trafia do tego logu.

Po błędzie HTTP 504 ponów to samo żądanie bez restartowania backendu. Proces przechowuje ukończone etapy dla maksymalnie czterech przerwanych raportów. Wznawianie dotyczy identycznych danych wejściowych, w tym zdań, cytatów i identyfikatorów. Etap, który przekroczył limit, uruchomi się ponownie. Backend nie zapisuje przerwanego raportu jako kompletnego. Zmiana procesu, restart lub usunięcie najstarszych wpisów z pamięci może wymagać ponownego wykonania pracy.

Pełny wynik analizy raportu może być już w pamięci backendu. Do porównań używaj tych samych raportów i modelu, z pustą pamięcią wyników backendu i rozgrzanym modelem. Pierwsze uruchomienie Ollamy mierz osobno.

## Opcjonalne wyszukiwanie semantyczne

Po uruchomieniu profilu `local-llm` pobierz model poleceniem `docker compose exec -T ollama ollama pull all-minilm`. Ustaw `OLLAMA_EMBED_MODEL=all-minilm` w lokalnej konfiguracji Compose i odtwórz usługę backendu poleceniem `docker compose up -d backend`. Pusta wartość wyłącza tę opcję. Wyszukiwanie wektorowe dodaje do trzech pominiętych fragmentów. Przy niedostępności modelu wektorowego pozostaje wybór regułowy.
