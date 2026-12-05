def test_teacher_console_served_on_teacher_machine(client):
    response = client.get("/")

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert 'id="teacher-console"' in response.text


def test_students_opening_root_are_sent_to_student_view(remote_client):
    response = remote_client.get("/", follow_redirects=False)

    assert response.status_code == 307
    assert response.headers["location"] == "/s"


def test_student_view_served_to_anyone(remote_client):
    response = remote_client.get("/s")

    assert response.status_code == 200
    assert 'id="student-view"' in response.text


def test_static_assets_served(client):
    response = client.get("/static/js/socket.js")

    assert response.status_code == 200
    assert "javascript" in response.headers["content-type"]


def test_static_assets_are_revalidated_so_updates_reach_browsers(client):
    response = client.get("/static/css/base.css")

    assert response.headers["cache-control"] == "no-cache"
