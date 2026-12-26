-- Historique des contrôles qualité. Peut être relancé sans risque : rien n'est effacé.
CREATE SCHEMA IF NOT EXISTS quality;

CREATE TABLE IF NOT EXISTS quality.executions (
    id             bigserial PRIMARY KEY,
    run_id         text        NOT NULL UNIQUE,
    dataset        text        NOT NULL,
    executed_at    timestamptz NOT NULL,
    status         text        NOT NULL CHECK (status IN ('OK', 'KO', 'ERREUR')),
    score_global   double precision,
    nb_lignes      bigint,
    nb_regles      integer,
    nb_echecs      integer,
    nb_quarantaine bigint,
    rapport_url    text,
    message        text,                       -- seulement si status = 'ERREUR'
    alerte_le      timestamptz                 -- heure d'envoi de l'alerte
);
CREATE INDEX IF NOT EXISTS executions_dataset_date ON quality.executions (dataset, executed_at DESC);

CREATE TABLE IF NOT EXISTS quality.resultats_regles (
    id                     bigserial PRIMARY KEY,
    execution_id           bigint  NOT NULL REFERENCES quality.executions (id) ON DELETE CASCADE,
    regle                  text    NOT NULL,   -- identifiant dans regles.json
    colonne                text,
    dimension              text    NOT NULL,
    severite               text    NOT NULL,
    succes                 boolean NOT NULL,
    nb_valeurs_inattendues bigint  NOT NULL,
    details                jsonb   NOT NULL,   -- description, règle Great Expectations, tolérance, exemples
    UNIQUE (execution_id, regle)
);

-- Grafana lit avec le rôle « analyst », créé par sql/02_roles.sh.
DO $$
BEGIN
    IF EXISTS (SELECT FROM pg_roles WHERE rolname = 'analyst') THEN
        GRANT USAGE ON SCHEMA quality TO analyst;
        GRANT SELECT ON ALL TABLES IN SCHEMA quality TO analyst;
    END IF;
END $$;
