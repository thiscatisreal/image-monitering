from flask import Flask, render_template, jsonify, send_from_directory
import os
import json
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from pathlib import Path
import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv

# 환경변수 로드
load_dotenv()

app = Flask(__name__)
IMAGE_DIR = "./local_images"

# 이미지 파일 확장자
ALLOWED_EXTENSIONS = {'.png', '.jpg', '.jpeg', '.gif', '.bmp', '.webp'}

# PostgreSQL 데이터베이스 설정 (환경변수에서 로드)
DB_CONFIG = {
    'host': os.getenv('DB_HOST'),
    'port': int(os.getenv('DB_PORT', 5432)),
    'database': os.getenv('DB_NAME'),
    'user': os.getenv('DB_USER'),
    'password': os.getenv('DB_PASSWORD')
}

# DB 연결 풀 (재사용)
_db_connection = None
_code_cache = {}  # 코드-이름 캐시

def cleanup_old_files():
    """엊그제 이전 파일 삭제 (어제와 오늘만 유지)"""
    try:
        if not os.path.exists(IMAGE_DIR):
            return
        
        # 어제 날짜의 시작 시간 (엊그제 이전 파일 삭제)
        yesterday = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=1)
        cutoff_timestamp = yesterday.timestamp()
        
        deleted_count = 0
        deleted_size = 0
        
        for file in os.listdir(IMAGE_DIR):
            try:
                file_path = os.path.join(IMAGE_DIR, file)
                if os.path.isfile(file_path):
                    stat = os.stat(file_path)
                    file_mtime = stat.st_mtime
                    
                    # 엊그제 이전 파일 삭제
                    if file_mtime < cutoff_timestamp:
                        file_size = stat.st_size
                        os.remove(file_path)
                        deleted_count += 1
                        deleted_size += file_size
                        print(f"✓ 삭제: {file} (엊그제 이전 파일)")
            except Exception as e:
                print(f"파일 삭제 오류 {file}: {e}")
                continue
        
        if deleted_count > 0:
            size_mb = deleted_size / (1024 * 1024)
            print(f"총 {deleted_count}개 파일 ({size_mb:.2f} MB)이 삭제되었습니다.")
        else:
            print("삭제할 오래된 파일이 없습니다.")
    except Exception as e:
        print(f"파일 정리 오류: {e}")

def get_codes_from_xml(xml_path):
    """XML 파일에서 object name의 code들을 모두 추출 (여러 개 가능)"""
    try:
        if not os.path.exists(xml_path):
            return []
        
        tree = ET.parse(xml_path)
        root = tree.getroot()
        codes = []
        
        # 다양한 XML 구조 지원
        # 방법 1: <object><name code="...">
        for obj in root.findall('.//object'):
            name_elem = obj.find('name')
            if name_elem is not None:
                code = name_elem.get('code')
                if code and code not in codes:
                    codes.append(code)
                # 방법 2: <name>code</name> 형태
                elif name_elem.text:
                    code = name_elem.text.strip()
                    if code and code not in codes:
                        codes.append(code)
        
        # 방법 3: <object name="..." code="...">
        for obj in root.findall('.//object'):
            code = obj.get('code')
            if code and code not in codes:
                codes.append(code)
        
        return codes
    except Exception as e:
        print(f"XML 파싱 오류 {xml_path}: {e}")
        return []

def get_db_connection():
    """DB 연결 가져오기 (재사용)"""
    global _db_connection
    try:
        # 연결이 없거나 닫혀있으면 새로 생성
        if _db_connection is None or _db_connection.closed:
            _db_connection = psycopg2.connect(**DB_CONFIG)
        return _db_connection
    except Exception as e:
        print(f"DB 연결 생성 오류: {e}")
        _db_connection = None
        return None

def get_names_from_db(codes):
    """PostgreSQL에서 여러 코드에 해당하는 이름들 조회 (캐싱 및 연결 재사용)"""
    global _code_cache, _db_connection
    
    if not codes or len(codes) == 0:
        return []
    
    # 캐시에서 먼저 확인
    cached_names = []
    uncached_codes = []
    
    for code in codes:
        if code in _code_cache:
            cached_names.append((code, _code_cache[code]))
        else:
            uncached_codes.append(code)
    
    # 캐시에 없는 코드만 DB에서 조회
    if uncached_codes:
        try:
            conn = get_db_connection()
            if conn is None:
                return []
            
            cursor = conn.cursor(cursor_factory=RealDictCursor)
            
            # mv_food_container_info 테이블에서 여러 코드로 이름 조회
            placeholders = ','.join(['%s'] * len(uncached_codes))
            query = f"""
                SELECT food_name, code
                FROM mv_food_container_info 
                WHERE code IN ({placeholders}) AND lang = 'ko'
            """
            cursor.execute(query, uncached_codes)
            results = cursor.fetchall()
            
            cursor.close()
            
            # 조회 결과를 캐시에 저장
            for result in results:
                _code_cache[result['code']] = result['food_name']
                cached_names.append((result['code'], result['food_name']))
            
        except psycopg2.OperationalError as e:
            print(f"DB 연결 오류 (codes: {uncached_codes}): {e}")
            # 연결 오류 시 연결 초기화
            _db_connection = None
        except psycopg2.Error as e:
            print(f"DB 쿼리 오류 (codes: {uncached_codes}): {e}")
        except Exception as e:
            print(f"DB 조회 오류 (codes: {uncached_codes}): {type(e).__name__}: {e}")
    
    # 코드 순서대로 이름 리스트 반환
    name_dict = dict(cached_names)
    names = [name_dict.get(code, None) for code in codes if code in name_dict]
    return names

def get_images():
    """로컬 이미지 디렉토리에서 이미지 목록 가져오기 (오늘 이후 파일만)"""
    global _code_cache
    
    try:
        if not os.path.exists(IMAGE_DIR):
            return []
            
        # 오늘 날짜의 시작 시간
        #today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        #today_timestamp = today_start.timestamp()
        # 2025-12-04 이후 파일만 표시
        cutoff_date = datetime(2025, 12, 4, 0, 0, 0)
        cutoff_timestamp = cutoff_date.timestamp()
        
        images = []
        all_codes = set()  # 모든 코드를 모아서 처리
        
        # 1단계: 이미지 파일 정보 수집 및 코드 추출
        for file in os.listdir(IMAGE_DIR):
            try:
                file_path = os.path.join(IMAGE_DIR, file)
                if os.path.isfile(file_path):
                    ext = Path(file).suffix.lower()
                    if ext in ALLOWED_EXTENSIONS:
                        stat = os.stat(file_path)
                        file_mtime = stat.st_mtime
                        
                        # 2025-12-04 이후 파일만 포함
                        if file_mtime >= cutoff_timestamp:
                            # 동일한 파일명의 XML 파일 찾기
                            xml_path = os.path.splitext(file_path)[0] + '.xml'
                            codes = get_codes_from_xml(xml_path)
                            
                            # 모든 코드 수집
                            if codes:
                                all_codes.update(codes)
                            
                            images.append({
                                'name': file,
                                'size': stat.st_size,
                                'modified': datetime.fromtimestamp(file_mtime).isoformat(),
                                'codes': codes if codes else []
                            })
            except Exception as e:
                print(f"파일 처리 오류 {file}: {e}")
                continue
        
        # 2단계: 모든 코드를 한 번에 조회 (캐싱 및 연결 재사용)
        code_to_name = {}
        if all_codes:
            # 캐시에서 먼저 확인
            for code in all_codes:
                if code in _code_cache:
                    code_to_name[code] = _code_cache[code]
            
            # 캐시에 없는 코드만 DB에서 조회
            uncached_codes = [code for code in all_codes if code not in _code_cache]
            if uncached_codes:
                try:
                    conn = get_db_connection()
                    if conn:
                        cursor = conn.cursor(cursor_factory=RealDictCursor)
                        
                        placeholders = ','.join(['%s'] * len(uncached_codes))
                        query = f"""
                            SELECT food_name, code
                            FROM mv_food_container_info 
                            WHERE code IN ({placeholders}) AND lang = 'ko'
                        """
                        cursor.execute(query, uncached_codes)
                        results = cursor.fetchall()
                        
                        cursor.close()
                        
                        # 조회 결과를 캐시에 저장하고 매핑에 추가
                        for result in results:
                            _code_cache[result['code']] = result['food_name']
                            code_to_name[result['code']] = result['food_name']
                except Exception as db_error:
                    print(f"DB 일괄 조회 실패 (계속 진행): {db_error}")
        
        # 3단계: 각 이미지에 이름 정보 추가
        for image in images:
            if image['codes']:
                image['food_names'] = [code_to_name.get(code) for code in image['codes'] if code in code_to_name]
            else:
                image['food_names'] = []
        
        # 수정 시간 기준으로 정렬 (최신순)
        images.sort(key=lambda x: x['modified'], reverse=True)
        return images
    except Exception as e:
        print(f"get_images 오류: {e}")
        import traceback
        traceback.print_exc()
        return []

@app.route('/')
def index():
    """메인 페이지"""
    return render_template('index.html')

@app.route('/api/images')
def api_images():
    """이미지 목록 API"""
    try:
        images = get_images()
        return jsonify(images)
    except Exception as e:
        print(f"API 오류: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/images/<filename>')
def serve_image(filename):
    """이미지 파일 제공"""
    return send_from_directory(IMAGE_DIR, filename)

if __name__ == '__main__':
    # 이미지 디렉토리 생성
    os.makedirs(IMAGE_DIR, exist_ok=True)
    
    # 서버 시작 시 오래된 파일 정리
    print("=" * 50)
    print("오래된 파일 정리 중...")
    print("=" * 50)
    cleanup_old_files()
    print()
    
    # 서버 시작 시 DB 연결 테스트
    print("DB 연결 테스트 중...")
    conn = get_db_connection()
    if conn:
        print("✓ DB 연결 성공 (연결 재사용 활성화)")
    else:
        print("✗ DB 연결 실패")
    
    PORT = 5001  # 포트 번호 (5000이 사용 중이면 변경)
    
    print("=" * 50)
    print("이미지 모니터링 웹 서버 시작")
    print("=" * 50)
    print("📅 어제와 오늘 데이터만 표시됩니다")
    print("🗑️  엊그제 이전 파일은 자동으로 삭제됩니다")
    print("⚡ 성능 최적화: DB 연결 재사용 및 캐싱 활성화")
    print(f"로컬 접속: http://localhost:{PORT}")
    print(f"외부 접속을 원하면 포트 포워딩 또는 터널링을 설정하세요")
    print("=" * 50)
    
    # 외부 접근을 위해 host='0.0.0.0' 사용
    try:
        app.run(host='0.0.0.0', port=PORT, debug=True)
    finally:
        # 서버 종료 시 DB 연결 정리
        if _db_connection and not _db_connection.closed:
            _db_connection.close()
            print("✓ DB 연결 종료")

