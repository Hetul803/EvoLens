# Local data and security

Settings reports real runtime, database, artifact, private-import, model, inference, and
export locations plus file counts and storage use. Projects use recoverable soft deletion;
archives and previous immutable evidence remain available until explicit local removal.

The default API bind is loopback. Startup refuses a non-loopback bind unless
`EVOLENS_AUTH_BOUNDARY` declares `authenticated_reverse_proxy` or
`private_network_gateway`. These declarations are deployment prerequisites, not an
authentication implementation. CORS defaults to the two local web origins and supports
GET/POST/PATCH/DELETE. Every response has an `X-Request-ID` exposed to the browser.

The browser never receives `OPENAI_API_KEY`. Raw private spectra and complete private records
are not sent to OpenAI by default. Contextual Scientist calls use bounded summaries and
require explicit approval before a private summary is eligible. Add the only manual secret
to the ignored repository `.env`:

```dotenv
OPENAI_API_KEY=your_real_key_here
OPENAI_MODEL=gpt-5.6-sol
```

Physical validation, public multi-tenancy, and unauthenticated internet exposure are out of
scope.
