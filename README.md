# 이미지 모니터링 시스템

외부 접근이 불가한 서버의 이미지를 로컬로 가져와서 실시간으로 웹에서 확인할 수 있는 시스템입니다.

## 기능

- 🔄 SSH/SFTP를 통한 자동 이미지 동기화
- 🌐 웹 브라우저에서 실시간 이미지 확인
- 📱 반응형 디자인
- ⚡ 자동 새로고침 (3초마다)

## 설치 방법

1. 필요한 패키지 설치:
```bash
pip install -r requirements.txt
```

2. 환경변수 설정:
```bash
cp .env.example .env
```

`.env` 파일을 열어 데이터베이스 정보를 입력하세요:
```
DB_HOST=your_db_host
DB_PORT=5432
DB_NAME=your_db_name
DB_USER=your_db_user
DB_PASSWORD=your_db_password
```

## 사용 방법

### 1. 이미지 모니터링 스크립트 실행

`grep_files.py` 파일을 열어서 다음 정보를 수정하세요:

```python
HOST = "192.168.1.123"           # 서버 IP 주소
USERNAME = "ubuntu"               # SSH 사용자명
REMOTE_PATH = "/path/to/images"  # 서버의 이미지 경로
LOCAL_PATH = "./local_images"     # 로컬 저장 경로
PASSWORD = None                   # 비밀번호 (또는 None)
KEY_FILE = None                   # SSH 키 파일 경로 (또는 None)
```

터미널 1에서 이미지 모니터링 실행:
```bash
python grep_files.py
```

### 2. 웹 서버 실행

터미널 2에서 웹 서버 실행:
```bash
python app.py
```

### 3. 브라우저에서 접속

- 로컬 접속: http://localhost:5001
- 같은 네트워크의 다른 기기: http://[본인IP]:5001

## 외부 접근 설정

외부에서 접근하려면 다음 방법 중 하나를 사용하세요:

### 방법 1: 포트 포워딩 (라우터 설정)
라우터에서 포트 5000을 본인 컴퓨터로 포워딩

### 방법 2: SSH 터널링
```bash
ssh -R 5001:localhost:5001 user@external-server
```

### 방법 3: ngrok 사용 (가장 간단)

먼저 ngrok을 설치하세요:

**macOS (Homebrew 사용):**
```bash
brew install ngrok/ngrok/ngrok
```

**또는 직접 다운로드:**
1. https://ngrok.com/download 에서 다운로드
2. 압축 해제 후 실행 파일을 PATH에 추가

**ngrok 실행:**
```bash
ngrok http 5001
```

실행 후 표시되는 URL (예: `https://xxxx-xx-xx-xx-xx.ngrok-free.app`)로 외부에서 접근할 수 있습니다.

## 파일 구조

```
Image Monitering/
├── grep_files.py      # 이미지 모니터링 및 다운로드 스크립트
├── app.py             # Flask 웹 서버
├── templates/
│   └── index.html     # 웹 인터페이스
├── local_images/      # 다운로드된 이미지 저장 폴더 (자동 생성)
├── requirements.txt   # Python 패키지 목록
├── .env.example       # 환경변수 템플릿
└── .env               # 환경변수 파일 (git에 포함되지 않음)
```

## 주의사항

- SSH 연결이 안정적인지 확인하세요
- 서버의 이미지 경로가 올바른지 확인하세요
- 방화벽 설정을 확인하세요 (포트 5001)
- macOS에서 포트 5000은 AirPlay Receiver가 사용하므로 포트 5001을 사용합니다

