"""Local synthetic release for a future HTTPS tunnel. Does not start a tunnel."""
import os, sys, tempfile, shutil, getpass, socket
from pathlib import Path
root=Path(__file__).resolve().parent
server=root
ui=root/'frontend'/'dist'
port=8019

def read_password(role, used):
    while True:
        value = getpass.getpass(f"{role} password (hidden, 20-72 ASCII characters): ")
        if len(value) < 20:
            print("Too short. Enter at least 20 characters.")
        elif len(value.encode("utf-8")) > 72:
            print("Too long. Maximum 72 bytes. Try 20-72 ASCII characters.")
        elif value in used:
            print("Already used for another role. Choose a different password.")
        elif value != getpass.getpass(f"Confirm {role} password (hidden): "):
            print("Entries did not match. Retry this role.")
        else:
            print(f"{role} password accepted.")
            return value

def main():
    with socket.socket() as probe:
        probe.bind(('127.0.0.1',port))
    assert (ui/'index.html').is_file()
    sys.path.insert(0,str(server))
    with tempfile.TemporaryDirectory(prefix='acados-isolated-') as directory:
        os.environ.update(ACADOS_DATA_ROOT=directory, ACADOS_LOW_RESOURCE='1',
            OLLAMA_BASE_URL='http://127.0.0.1:11434', OLLAMA_EMBED_MODEL='nomic-embed-text',
            ACADOS_COOKIE_NAME='__Host-acados-demo', LANGCHAIN_TRACING_V2='false',
            LANGSMITH_TRACING='false', ANONYMIZED_TELEMETRY='False')
        from backend.app import config
        if config.DATA_DIR.resolve()!=Path(directory).resolve()/'preview-small' or config.DB_PATH.exists():
            raise RuntimeError('Unexpected storage path')
        for name in ('demo_attendance_policy.txt','demo_syllabus_overview.txt','demo_academic_support_guidelines.txt'):
            shutil.copyfile(server/'backend/data/policies'/name,config.POLICIES_DIR/name)
        from backend.app.main import app
        from fastapi.staticfiles import StaticFiles
        import uvicorn
        app.mount('/',StaticFiles(directory=str(ui),html=True),name='website')
        if '--check' in sys.argv:
            assert any(getattr(r,'path',None)=='/api/auth/login' for r in app.routes)
            print('Isolated storage, application import and login route OK. No service started.')
            return
        used = set()
        for role in ('STUDENT','FACULTY','ADMIN'):
            value = read_password(role, used)
            used.add(value)
            os.environ['ACADOS_'+role+'_PASSWORD'] = value
        print('Local only. Secure login requires HTTPS. No tunnel opened.')
        uvicorn.run(app,host='127.0.0.1',port=port,access_log=False)

if __name__=='__main__':
    main()

