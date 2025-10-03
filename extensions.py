# extensions.py

from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_login import LoginManager
from flask_cors import CORS

# Initialize Flask extensions globally (they'll be attached to app in app.py)
db = SQLAlchemy()
migrate = Migrate()
login_manager = LoginManager()
cors = CORS()
