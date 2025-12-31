import os
import time
from datetime import datetime, timezone, timedelta
from paramiko import SSHClient, AutoAddPolicy
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

class ImageMonitor:
    def __init__(self, host, username, remote_path, local_path, port=22, password=None, key_file=None):
        self.host = host
        self.username = username
        self.remote_path = remote_path
        self.local_path = local_path
        self.port = port
        self.password = password
        self.key_file = key_file
        self.ssh = None
        self.sftp = None
        
        # 로컬 이미지 디렉토리 생성
        os.makedirs(self.local_path, exist_ok=True)
        
    def connect(self):
        """SSH 연결"""
        self.ssh = SSHClient()
        self.ssh.set_missing_host_key_policy(AutoAddPolicy())
        
        connect_params = {
            'hostname': self.host,
            'port': self.port,
            'username': self.username
        }
        
        if self.key_file:
            connect_params['key_filename'] = self.key_file
            self.ssh.connect(**connect_params)
        elif self.password:
            connect_params['password'] = self.password
            self.ssh.connect(**connect_params)
        else:
            self.ssh.connect(**connect_params)
        
        self.sftp = self.ssh.open_sftp()
        print(f"✓ {self.host}:{self.port}에 연결되었습니다.")
        
    def disconnect(self):
        """SSH 연결 종료"""
        if self.sftp:
            self.sftp.close()
        if self.ssh:
            self.ssh.close()
        print("✓ 연결이 종료되었습니다.")
        
    def get_yesterday_start_timestamp(self):
        """어제 날짜의 시작 시간(00:00:00) 타임스탬프 반환 (어제와 오늘만)"""
        yesterday = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=1)
        return yesterday.timestamp()
    
    def sync_images(self):
        """서버의 이미지를 로컬로 동기화 (어제와 오늘만)"""
        try:
            remote_files = self.sftp.listdir(self.remote_path)
            downloaded_count = 0
            yesterday_start = self.get_yesterday_start_timestamp()
            
            print(f"📅 어제와 오늘 파일만 동기화합니다...")
            
            for file in remote_files:
                # 이미지 파일과 XML 파일 필터링
                is_image = file.lower().endswith(('.png', '.jpg', '.jpeg', '.gif', '.bmp', '.webp'))
                is_xml = file.lower().endswith('.xml')
                
                if is_image or is_xml:
                    remote_file_path = f"{self.remote_path}/{file}"
                    local_file_path = os.path.join(self.local_path, file)
                    
                    try:
                        # 원격 파일의 수정 시간 확인
                        remote_stat = self.sftp.stat(remote_file_path)
                        remote_mtime = remote_stat.st_mtime
                        
                        # 어제 이후 파일인지 확인 (어제와 오늘만)
                        if remote_mtime < yesterday_start:
                            continue  # 어제 이전 파일은 건너뛰기
                        
                        # 파일이 없거나 원격 파일이 더 최신인 경우 다운로드
                        if not os.path.exists(local_file_path):
                            self.sftp.get(remote_file_path, local_file_path)
                            file_date = datetime.fromtimestamp(remote_mtime).strftime('%Y-%m-%d %H:%M:%S')
                            file_type = "이미지" if is_image else "XML"
                            print(f"✓ 다운로드 [{file_type}]: {file} ({file_date})")
                            downloaded_count += 1
                        else:
                            # 파일 크기 비교로 업데이트 확인
                            local_stat = os.stat(local_file_path)
                            if remote_mtime > local_stat.st_mtime:
                                self.sftp.get(remote_file_path, local_file_path)
                                file_date = datetime.fromtimestamp(remote_mtime).strftime('%Y-%m-%d %H:%M:%S')
                                file_type = "이미지" if is_image else "XML"
                                print(f"✓ 업데이트 [{file_type}]: {file} ({file_date})")
                                downloaded_count += 1
                    except Exception as e:
                        print(f"✗ 처리 실패 {file}: {e}")
            
            if downloaded_count > 0:
                print(f"총 {downloaded_count}개 파일이 동기화되었습니다.")
            return downloaded_count
            
        except Exception as e:
            print(f"✗ 동기화 오류: {e}")
            return 0
    
    def monitor(self, interval=5):
        """주기적으로 이미지 동기화"""
        self.connect()
        
        try:
            while True:
                self.sync_images()
                time.sleep(interval)
        except KeyboardInterrupt:
            print("\n모니터링을 중지합니다...")
        finally:
            self.disconnect()


if __name__ == "__main__":
    # 설정 (여기에 실제 정보를 입력하세요)
    HOST = "34.22.89.12"
    USERNAME = "ubuntu"
    PORT = 22  # SSH 포트
    REMOTE_PATH = "/mnt/gpu_test_2/gpu_test/"  # 서버의 이미지 경로
    LOCAL_PATH = "./local_images"    # 로컬 저장 경로
    PASSWORD = None  # 비밀번호 또는 None
    KEY_FILE = "/Users/meow/Downloads/gcp-upload-key.txt"  # SSH 키 파일 경로 또는 None
    
    # 모니터링 시작 (5초마다 체크)
    monitor = ImageMonitor(HOST, USERNAME, REMOTE_PATH, LOCAL_PATH, PORT, PASSWORD, KEY_FILE)
    monitor.monitor(interval=5)
