from starlette.staticfiles import StaticFiles


class NoCacheStaticFiles(StaticFiles):
    """Make browsers re-check the UI files on every load, so edits show up right away."""

    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response
