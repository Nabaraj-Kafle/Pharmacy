# Pharmacy Management Backend

## Project overview

This project is a backend API for a pharmacy with multiple branches. It manages staff accounts, branches, medicines, stock, and sales invoices.

Users have one of three roles: Super Admin, Branch Admin, or Staff. Branch data is limited to the branches a user is allowed to access. Medicine batches store their own price and expiry date, while stock is tracked separately for each branch. When a sale is created, the invoice and stock changes are saved in one database transaction so a failed sale does not leave stock half-updated.

## Technologies used

- **Python** and **Django** for the application.
- **Django REST Framework** for the API endpoints and request validation.
- **PostgreSQL** for storing the data and enforcing database constraints.
- **SimpleJWT** for token-based authentication.
- **drf-spectacular** for the OpenAPI schema, Swagger UI, and ReDoc pages.
- **python-dotenv** for loading local settings from a `.env` file.

## Installation and setup instructions

You need Python, PostgreSQL, and `pip`. Start PostgreSQL before creating the project database. From the project folder, create and activate a virtual environment, then install the packages:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

The virtual environment keeps this project's Python packages separate from other projects. The last command creates a local `.env` file from the example settings; edit it before starting the application.

## Environment variables and database configuration

Create a PostgreSQL database named `pharmacy` (or change `DB_NAME` in `.env` to match your database):

```powershell
psql -U postgres -c "CREATE DATABASE pharmacy;"
```

Set the connection details in `.env`. The settings are grouped below; `.env.example` includes local development values.

- `DJANGO_SECRET_KEY`, `DJANGO_DEBUG`, and `DJANGO_ALLOWED_HOSTS` control Django's secret key, debug mode, and accepted hosts.
- `DJANGO_TIME_ZONE` sets the timezone used by the application.
- `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, and `DB_PORT` configure the PostgreSQL connection. `DB_CONN_MAX_AGE` controls how long connections are reused.
- `JWT_ACCESS_MINUTES` and `JWT_REFRESH_DAYS` set the access and refresh token lifetimes.

Use your own secret key and database credentials outside local development. Keep `.env` private; it should not be committed to Git.

## Database migration instructions

Migrations create and update the database tables. Run them after configuring the database. You can then create an administrator account; it is assigned the Super Admin role.

```powershell
python manage.py migrate
python manage.py createsuperuser
```

## How to run the application and tests

Start the development server from the project folder:

```powershell
python manage.py runserver
```

The API will be available at `http://127.0.0.1:8000/`. Keep the server running while using the API or opening its documentation.

Run the tests:

```powershell
python manage.py test
```

The tests use PostgreSQL and create a temporary test database. Make sure the configured database user has permission to create databases.

## API documentation access

Start the server, then open a documentation page in your browser:

- Swagger: `http://127.0.0.1:8000/api/docs/`
- ReDoc: `http://127.0.0.1:8000/api/redoc/`
- OpenAPI schema: `http://127.0.0.1:8000/api/schema/`

For protected endpoints, get an access token from `POST /api/auth/login/`. In Swagger, select **Authorize** and enter the token to try authenticated requests.
