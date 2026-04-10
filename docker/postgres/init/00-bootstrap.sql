SELECT 'CREATE DATABASE lightrag'
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'lightrag')
\gexec

SELECT 'CREATE DATABASE project_memory'
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'project_memory')
\gexec

\connect lightrag

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS age;

CREATE SCHEMA IF NOT EXISTS lightrag;
ALTER DATABASE lightrag SET search_path TO public;

\connect project_memory

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS age;

CREATE SCHEMA IF NOT EXISTS project_memory;
ALTER DATABASE project_memory SET search_path TO project_memory, public;
