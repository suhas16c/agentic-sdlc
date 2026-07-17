"""Azure Functions Python v2 entry point."""

import azure.durable_functions as df

from blueprints.activities import bp as activities_bp
from blueprints.orchestrations import bp as orchestrations_bp
from blueprints.watchdog import bp as watchdog_bp
from blueprints.webhooks import bp as webhooks_bp


app = df.DFApp()
app.register_blueprint(webhooks_bp)
app.register_blueprint(orchestrations_bp)
app.register_blueprint(activities_bp)
app.register_blueprint(watchdog_bp)
