-- Apply after Pigsty pg-db.sql, before the first Keycloak migration.
-- Keep identity data out of the cluster's shared application roles.
\set ON_ERROR_STOP on
REVOKE CREATE ON DATABASE keycloak FROM dbrole_admin;
REVOKE ALL ON SCHEMA public FROM PUBLIC, dbrole_readonly, dbrole_offline, dbrole_readwrite, dbrole_admin;
GRANT USAGE, CREATE ON SCHEMA public TO keycloak;

ALTER DEFAULT PRIVILEGES FOR ROLE keycloak REVOKE ALL ON SCHEMAS FROM dbrole_readonly, dbrole_offline, dbrole_readwrite, dbrole_admin;
ALTER DEFAULT PRIVILEGES FOR ROLE keycloak REVOKE ALL ON TABLES FROM dbrole_readonly, dbrole_offline, dbrole_readwrite, dbrole_admin;
ALTER DEFAULT PRIVILEGES FOR ROLE keycloak REVOKE ALL ON SEQUENCES FROM dbrole_readonly, dbrole_offline, dbrole_readwrite, dbrole_admin;
ALTER DEFAULT PRIVILEGES FOR ROLE keycloak REVOKE ALL ON FUNCTIONS FROM PUBLIC, dbrole_readonly, dbrole_offline, dbrole_readwrite, dbrole_admin;
