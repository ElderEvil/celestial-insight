# Maintenance review, 13 December 2026

## Release checks

- Django 5.2.20 and django-allauth 65.23.1 passed the production system check and the 370-test suite. The Python environment had no known advisories in the post-update pip-audit scan. This check covers installed Python distributions only.
- The production dependency export went from 73 to 57 pinned entries. PydanticAI still uses 0.0.19 with the OpenAI extra. Keep the major migration separate and test structured responses, usage accounting, provider errors and OpenRouter compatibility against saved fixtures before switching.
- Removed the unreferenced question validator and random spread selector. Both current web and API paths still have consumers. In particular, the support agent validates API questions before a draw.
- On the same local host, three alternating runs of each container with networking disabled loaded Django and resolved the URL configuration. Median process peak RSS went from 96.8 to 89.4 MiB. Median CPU time went from 2.213 to 2.135 seconds. These startup samples do not measure sustained traffic. Keep resource limits unchanged until there are peak readings under concurrent interpretation requests.

## Jev routing

The opt-in classifier now checks scope, theme, intent, emotional sensitivity and four safety categories together. The [deployment guide](../deploy/README.md#optional-spread-matching) describes the fallback and storage rules.

Two synthetic live checks covered one English question about a single step at work and one Ukrainian question expressing fear about medication costs. Jev recognized the requested scope in the first and returned health, financial and sensitivity flags in the second. These are smoke checks. Measure accuracy on a larger labeled bilingual sample before changing the confidence threshold. Track billed usage as well as HTTP calls because one request contains multiple questions. Keep raw visitor questions out of telemetry.
