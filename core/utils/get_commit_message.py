import git
from main import JAVA_REPO_PATH

def get_commit_message(repo,commit):
    repo = git.Repo(f"{JAVA_REPO_PATH}/{repo}")
    commit = repo.commit(commit)
    return commit.message