# 완성 자료를 구글 드라이브에 올리는 방법

모든 채널(풍수야놀자, 사이다 스토리, 웃긴 사연 등)에 공통으로 쓴다.

## 동기화 폴더 (Google Drive 데스크톱)
- PC: Windows (`hyeongung`), Google Drive 데스크톱 설치됨 (2026-12-16)
- 내 드라이브 = **`G:\내 드라이브`**
- 채널 폴더: `G:\내 드라이브\<채널폴더>\NN_주제\`
  - 풍수야놀자 → `G:\내 드라이브\풍수야놀자\`
  - 웃긴 사연 → `G:\내 드라이브\웃긴사연\`
  - 사이다 스토리 → `G:\내 드라이브\사이다스토리\` (처음 올릴 때 만든다)
- 한 편 폴더에 넣을 것: `<주제>_shorts.mp4`, `업로드.txt`, `검토.md`

## 순서
1. 결과 파일을 프로젝트 공유 폴더(`/mnt/project-files/<채널>/NN_주제/`)에 둔다.
2. 사용자 PC가 연결돼 있으면 `device_request_folder_access` 로 `G:\내 드라이브` 를 요청하고,
   `device_commit_files` 로 `G:\내 드라이브\<채널폴더>\NN_주제\파일명` 에 저장한다. 드라이브 데스크톱이 알아서 올린다.
3. PC가 연결돼 있지 않으면 글(업로드.txt, 검토.md)만 드라이브 커넥터로 올리고,
   영상은 대화에 첨부한 뒤 그렇다고 알린다.

## 크기 한도 (중요)
- 드라이브 커넥터(`create_file`): 파일당 약 **7MB** → 영상은 못 올린다.
- `device_commit_files` 를 `stagedPath` 로 보낼 때: 파일당 **25MB**.
  → 영상은 **24MB 이하**로 만든다. 넘으면 2패스로 다시 인코딩한다(해상도·길이 유지):
  ```
  B=$(( 23*8*1000 / 길이초 - 200 ))k   # 영상 비트레이트, 음성 약 180k 별도
  ffmpeg -y -i 원본.mp4 -c:v libx264 -preset fast -b:v $B -pass 1 -an -f mp4 /dev/null
  ffmpeg -y -i 원본.mp4 -c:v libx264 -preset fast -b:v $B -maxrate 6000k -bufsize 8000k -pass 2 -c:a copy -movflags +faststart 결과.mp4
  ```
- 파일을 조각내서 보내고 PC에서 합치는 방법은 PC의 리눅스 작업 환경이 필요해서(디스크 여유 17GB) 지금은 쓸 수 없다.
