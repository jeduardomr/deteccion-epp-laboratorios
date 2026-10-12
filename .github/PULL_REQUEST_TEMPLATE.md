## Qué cambia

<!-- Una o dos frases. Enlaza el issue si existe. -->

## Cómo se verificó

- [ ] `docker compose up --build` arranca sin errores en los logs
- [ ] `curl http://localhost:5000/api/stats` responde 200
- [ ] Revisé las páginas afectadas (`/`, `/database`, `/reportes`)

## Checklist

- [ ] Si toqué modelos de SQLAlchemy, actualicé también `app/db/init/setup_db.sql`
- [ ] Si agregué variables de entorno, las documenté en `.env.example` y en el README
- [ ] Los timestamps usan `get_mexico_time()` / `to_mexico_time()`
- [ ] No hay credenciales ni IPs hardcodeadas
