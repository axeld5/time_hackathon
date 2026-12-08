# BiscuitPilot engineering instructions

- Read [docs/API_CONTRACT.md](docs/API_CONTRACT.md) before changing any model, query, route, fixture, client or screen. Evolution of the datamodel need human approval

- BiscuitPilot is a procurement-risk platform. A biscuit factory is seed data, not a dependency, universal recipe, default organization, or product name in framework code. We need to respect strict sepration between code and data.
- **Keep backend and frontend only connected by well specified enpoints** : The front should not repare what the back is lacking, the back does the computation and store in the database, the front call the endpoints of the api dedicated to recovering what has been precmputed in database.
- **ClickHouse is the source of truth.** GETs only read persisted data or deterministic simple transformations of it. Forecasting (with timestral), planning and discovery are separate concerns and should not interact with the front direclty
- Python has to follow best pratice, we need to use python 3.12+ typing, use enums instead of free text as much as possible. Avoided repeated if when switch case statements are more appropraites

This project is a hackathon, moving fast is important, carefullness should be limited to what is absolutly critical. You can use subagent with neutral prompt to verify implementation