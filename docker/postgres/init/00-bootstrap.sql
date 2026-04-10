SELECT 'CREATE DATABASE project_memory'
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'project_memory')
\gexec

\connect project_memory

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS age;

CREATE SCHEMA IF NOT EXISTS project_memory;
ALTER DATABASE project_memory SET search_path TO project_memory, public;
