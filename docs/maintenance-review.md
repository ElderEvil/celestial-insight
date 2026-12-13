# Maintenance review, 13 December 2026

## Release checks

- Django 5.2.20 and django-allauth 65.23.1 passed the production system check and the 370-test suite. The Python environment had no known advisories in the post-update pip-audit scan. This check covers installed Python distributions only.
- The production dependency export went from 73 to 57 pinned entries. PydanticAI still uses 0.0.19 with the OpenAI extra. Keep the major migration separate and test structured responses, usage accounting, provider errors and OpenRouter compatibility against saved fixtures before switching.
- Removed the unreferenced question validator and random spread selector. Both current web and API paths still have consumers. In particular, the support agent validates API questions before a draw.
- On the same local host, three alternating runs of each container with networking disabled loaded Django and resolved the URL configuration. Median process peak RSS went from 96.8 to 89.4 MiB. Median CPU time went from 2.213 to 2.135 seconds. These startup samples do not measure sustained traffic. Keep resource limits unchanged until there are peak readings under concurrent interpretation requests.

## Next Jev experiment

The current opt-in web flow uses one Jev request to select among active spreads. Keep manual spreads and cards-only draws local. Keep the four-second deadline, quota checks and local theme/intent fallback in `tarot/services/spread_match.py`.

Try a second Choice in the same `system_one` call to distinguish one immediate action, a timeline, and a multi-factor question. Use only the question already submitted for spread matching. Test whether the extra classification can prevent a broad topic from overriding a specific request, such as “What one step can I take at work today?” Keep the existing local choice when the result is uncertain. Never change the selected guide, tone or provider on this signal.

Compare the existing and proposed recommendations on synthetic English and Ukrainian questions covering all five spreads, ambiguous requests and explicit requests for a single step. Record agreement with human labels, fallback rate, latency and billed usage. Check per-question pricing before rollout. Avoid storing raw visitor questions in telemetry. Changing provider routing or sending data for additional purposes would require revisiting the consent text.
