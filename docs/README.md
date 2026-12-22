
# Podgląd projektu

## Raporty SEC i relacje

W [Swaggerze](http://127.0.0.1:8000/docs) wybierz sekcję **Relacje** lub **Analiza spółki**.
Instrukcje i przykłady znajdziesz w [analizie relacji](relacje.md) oraz [analizie produktów](produkty.md).

## Uruchomienie z kartą NVIDIA

W katalogu `PASGLLM` uruchom w PowerShellu

```powershell
docker compose -f docker-compose.yml -f docker-compose.gpu.yml --profile local-llm up -d --build
```

W konfiguracji GPU domyślnie działa `OLLAMA_MODEL=auto`. Przy pierwszej analizie backend
odczytuje całkowitą pamięć największej widocznej karty przez `nvidia-smi`.
Dla kart 8 GB (od 7680 do 8703 MiB) wybiera `qwen3.5:9b-q4_K_M`. Jeżeli modelu brakuje
w lokalnej usłudze `http://ollama:11434`, pierwsza analiza czeka na pobranie około 6,6 GB.
Model zostaje w wolumenie `ollama_data`. Można go też pobrać wcześniej poleceniem
`docker compose --profile local-llm exec ollama ollama pull qwen3.5:9b-q4_K_M`.

Przy innej wielkości pamięci lub braku odczytu pozostaje `gemma4:12b`, którą należy
pobrać osobno. Podstawowa konfiguracja bez pliku GPU nadal domyślnie używa Gemmy.
Żeby wymusić konkretny model, ustaw np. `OLLAMA_MODEL=qwen3:8b` w `.env`,
ponownie uruchom powyższe polecenie Compose i upewnij się, że model jest pobrany.
Dla zewnętrznego serwera Ollamy ustaw model ręcznie, ponieważ wykrywanie dotyczy karty backendu.

Podczas analizy sprawdź `docker compose --profile local-llm exec ollama ollama ps`.
Wartość `100% GPU` w kolumnie `PROCESSOR` oznacza, że cały model mieści się na karcie.
Zależy to m.in. od pamięci zajętej przez inne procesy.

## Wygląd strony
![Wygląd strony](wyglad_strony.png)

## Graf sprężynowy (działanie fizyki)
![Wykres 1](graf1.png)

## Wykres kołowy
![Wykres 2](graf2.png)

