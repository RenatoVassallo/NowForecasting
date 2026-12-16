# NowForecasting on LinkedIn: launch and routine

Strategy, calendar and Page texts (in Spanish): `plan_difusion.md`, kept local and out of the repository.

Drafts only: nothing here is posted automatically. Images live in the website repo,
`static/images/brand/` (regenerate with `python -m publish.brand --site <site>`).

## Assets

* Page logo or avatar: `nowforecasting_avatar_light.png` (or `_dark`), 400 x 400.
* Cover of a LinkedIn Page: `nowforecasting_linkedin_page_cover.es.png` (`.png` in English), 4200 x 700:
  dark, with the wordmark, one hairline across the cover (blue up to now, red after) and the three
  products under it (`python -m publish.brand --site <site> --cover`). The Page logo is the symbol.
* "Cómo leerlo" pieces, 1080 x 1350: `python -m publish.brand --site <site> --explainer band` writes
  `output/social/leer/01_banda/imagen.es.png` (and `imagen.en.png`); the post text sits beside it as
  `texto.es.txt`. A piece is dated by the data it shows, so it is made once, on request, and never by
  the routine run.
* Cover of a personal profile: `nowforecasting_linkedin_banner.png`, 1584 x 396.
* Default link preview: `nowforecasting_og.png`, 1200 x 627.
* Each bulletin's card: not under `brand/` but `static/images/nowcast/cards/<date>.png`
  (`.es.png` in Spanish), 1200 x 627: the nowcast and what moved it, no forecast.
* Horizontal logo: `nowforecasting_logo_light.svg` / `_dark.svg`, vector.

The cover keeps its content right of x = 480, clear of the profile photo.

## Routine (twice a month, after each bulletin)

`publish/site_export.py` writes one folder per bulletin, `output/social/<date>/`:
`post.es.txt` and `post.en.txt` (built from the bulletin's own numbers), `card.es.png` and
`card.en.png` (copies of the cards the site serves) and `run.txt`. `thread.es.txt` and `thread.en.txt` are
the X drafts (`publish/x_thread.py`): three or four posts under 280 characters, the card on the
first; the bracketed line above each post is not part of it. Post the text with the
card of the same language. The first line is the number and its band, the second the
change; then what moved it. The year's growth appears only when it needs no forecast
quarter; the forecast and the output gap stay on the site (owner decision, 2026-12-05).

```
output/social/
  2026-12-04/        post.es.txt  post.en.txt  card.es.png  card.en.png  run.txt
  leer/01_banda/     imagen.es.png  imagen.en.png  texto.es.txt
```

Suggested rhythm: English and Spanish on alternate bulletins, or Spanish on the
profile and English in a reply. Post on the bulletin day, mid-morning Lima time.

## Launch post (English)

> Introducing **NowForecasting**: Peru's GDP, nowcast in real time and forecast with
> uncertainty.
>
> Official GDP figures arrive about 50 days after a quarter ends. NowForecasting reads
> the monthly data as they are released and updates its estimate of the current
> quarter twice a month.
>
> What it does:
> · Nowcast: an equal-weight ensemble of a dynamic factor model, a monthly Bayesian VAR
>   and a bridge on INEI's sectoral flash, with bands from its own pseudo-real-time
>   back-test errors.
> · News: every revision is split exactly into the releases that caused it.
> · Forecast: a quarterly Bayesian VAR seven quarters ahead, with 30%, 60% and 90% bands,
>   and a scenario tool for China's growth, the terms of trade and business confidence.
> · Output gap and potential growth from an unobserved-components model.
> · Open data: the monthly and quarterly series the models read, a dictionary, and a
>   methodology note.
>
> Today's reading: 2026Q4 at 3.19% year on year (60% band: 2.3 to 3.9).
>
> Monitor, bulletins and data: https://renatovassallo.github.io/nowcast/
>
> Feedback is welcome, especially on what would make it useful for your work.
>
> #Peru #GDP #Nowcasting #Macroeconomics #Forecasting #OpenData

## Post de lanzamiento (español)

> Presento **NowForecasting**: el PBI de Perú, estimado en tiempo real y proyectado con
> su incertidumbre.
>
> El dato oficial del PBI llega unos 50 días después de cerrar el trimestre.
> NowForecasting lee los datos mensuales a medida que se publican y actualiza su
> estimación del trimestre en curso dos veces al mes.
>
> Qué hace:
> · Nowcast: un ensamble con pesos iguales de un modelo de factores dinámicos, un VAR
>   bayesiano mensual y una ecuación puente sobre el avance sectorial del INEI, con
>   bandas calibradas en sus propios errores en pseudo tiempo real.
> · Noticias: cada revisión se descompone exactamente en las publicaciones que la causaron.
> · Pronóstico: un VAR bayesiano trimestral a siete trimestres, con bandas al 30%, 60% y
>   90%, y una herramienta de escenarios para el crecimiento de China, los términos de
>   intercambio y la confianza empresarial.
> · Brecha del producto y crecimiento potencial con un modelo de componentes no observados.
> · Datos abiertos: las series mensuales y trimestrales que leen los modelos, un
>   diccionario y una nota metodológica.
>
> Lectura de hoy: 2026Q4 en 3,19% interanual (banda al 60%: 2,3 a 3,9).
>
> Monitor, boletines y datos: https://renatovassallo.github.io/es/nowcast/
>
> Comentarios bienvenidos, sobre todo sobre qué lo haría útil para tu trabajo.
>
> #Perú #PBI #Nowcasting #Macroeconomía #Pronósticos #DatosAbiertos

## Ideas for later posts (one idea per post, one chart each)

1. How a nowcast moves: one revision decomposed into its releases (the news chart).
2. Why bands, not a point: what a 60% band means and how often it has held (coverage).
3. Scenario of the month: China slowing by one standard deviation, and Peru's fan.
4. Output gap: UC model against the HP filter, and why the end of the sample matters.
5. Open data walkthrough: three lines of Python to load the panel.
