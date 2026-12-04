# Tests

Ils tournent sur une base Postgres **jetable** : le schéma `public` est supprimé puis recréé au début.

```bash
pip install -r api/requirements.txt -r worker/requirements.txt pytest
TEST_DATABASE_URL=postgresql://utilisateur@localhost:5432/fitted_test python -m pytest -q tests
```

N'indique jamais la base de production dans `TEST_DATABASE_URL`.
