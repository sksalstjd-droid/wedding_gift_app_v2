import click
from flask import Flask, redirect, url_for

from config import Config
from extensions import db, limiter, migrate
from models import AdminUser
from services.formatting import format_datetime, format_money
from services.security import hash_secret


def create_app(config_class=Config) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_class)

    if app.config.get("ENABLE_PROXY_FIX"):
        from werkzeug.middleware.proxy_fix import ProxyFix

        app.wsgi_app = ProxyFix(
            app.wsgi_app,
            x_for=app.config.get("PROXY_FIX_X_FOR", 1),
            x_proto=app.config.get("PROXY_FIX_X_PROTO", 1),
            x_host=app.config.get("PROXY_FIX_X_HOST", 1),
        )

    db.init_app(app)
    migrate.init_app(app, db)
    limiter.init_app(app)

    from blueprints.admin import admin_bp
    from blueprints.event import event_bp

    app.register_blueprint(admin_bp)
    app.register_blueprint(event_bp)

    app.jinja_env.filters["money"] = format_money
    app.jinja_env.filters["dt"] = format_datetime

    @app.route("/")
    def index():
        return redirect(url_for("admin.events"))

    @app.route("/healthz")
    def healthz():
        # Lightweight keep-awake probe for Render/UptimeRobot.
        # Intentionally avoids DB/auth checks so it stays cheap and reliable.
        return "ok", 200

    @app.errorhandler(429)
    def ratelimit_handler(error):
        return "시도 횟수가 많습니다. 잠시 후 다시 시도해 주세요.", 429

    @app.cli.command("init-db")
    def init_db_command():
        """Create database tables for early development."""
        db.create_all()
        click.echo("Database tables created.")

    @app.cli.command("create-admin")
    @click.option("--username", prompt=True)
    @click.option("--password", prompt=True, hide_input=True, confirmation_prompt=True)
    def create_admin_command(username: str, password: str):
        """Create or update the system administrator account."""
        user = AdminUser.query.filter_by(username=username).first()
        if user:
            user.password_hash = hash_secret(password)
            click.echo(f"Updated admin user: {username}")
        else:
            db.session.add(AdminUser(username=username, password_hash=hash_secret(password)))
            click.echo(f"Created admin user: {username}")
        db.session.commit()

    if app.config.get("AUTO_CREATE_TABLES"):
        with app.app_context():
            db.create_all()

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
