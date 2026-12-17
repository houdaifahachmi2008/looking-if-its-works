-- The app connects as a normal role (not a superuser), so row-level security between garages is enforced.
CREATE ROLE autocheck LOGIN PASSWORD 'autocheck';
CREATE DATABASE autocheck OWNER autocheck;
