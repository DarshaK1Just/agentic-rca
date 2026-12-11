# React console and Streamlit deployment

The existing `streamlit_app.py` remains the entry point. It loads the Python component host in `src/rca/react_app.py`, which serves compiled React assets from `frontend/dist`. The engine and all data operations continue to run in Python, inside the user's Streamlit session. No separate API server or Node process is needed in production.

## Frontend development

From `frontend`, run `npm ci` and `npm run build`. Ship the resulting `dist` directory alongside the Python sources. Streamlit Cloud uses those assets directly; it does not run the frontend build. Start the actual app with `streamlit run streamlit_app.py`.

Set `RCA_LEGACY_UI=1` to use the previous Streamlit interface. This is a rollback switch, not a separate backend.

## Data and security boundaries

Browser actions resolve opaque file IDs against a session-owned catalog. Uploaded `.log` and `.txt` files remain in private temporary directories. AI analysis is opt-in. Model-generated interpretation is not independent validation of causation. Tenant counts describe the selected corpus, not system availability or customer impact. Event references establish provenance, not claim entailment.

Temporary cleanup remains best effort. Production authentication, enforced retention, durable tenant storage and calibrated diagnostic evaluation are still outside this prototype. Large uploads travel through the component/Streamlit message channel and require realistic deployment testing.

## Reference fidelity

The four supplied images guide layout, visual density and component hierarchy. Illustrative integrations, confidence scores, system health indicators, settings and metrics are shown only when supported by the engine. The app does not assert YC affiliation.
