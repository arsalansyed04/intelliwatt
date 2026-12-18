package com.intelliwatt;
import org.springframework.http.*;import org.springframework.web.bind.annotation.*;import org.springframework.web.server.ResponseStatusException;import jakarta.servlet.http.HttpServletRequest;import java.time.Instant;import java.util.Map;
@RestControllerAdvice public class ApiErrorHandler {
 private static final org.slf4j.Logger log=org.slf4j.LoggerFactory.getLogger(ApiErrorHandler.class);
 @ExceptionHandler(ResponseStatusException.class) public ResponseEntity<Map<String,Object>> status(ResponseStatusException e,HttpServletRequest r){int s=e.getStatusCode().value();return ResponseEntity.status(e.getStatusCode()).body(Map.of("timestamp",Instant.now().toString(),"status",s,"error",HttpStatus.valueOf(s).getReasonPhrase(),"message",e.getReason()==null?"Request failed":e.getReason(),"path",r.getRequestURI()));}
 @ExceptionHandler(Exception.class) public ResponseEntity<Map<String,Object>> generic(Exception e,HttpServletRequest r){log.error("Unhandled error on {}",r.getRequestURI(),e);return ResponseEntity.status(500).body(Map.of("timestamp",Instant.now().toString(),"status",500,"error","Internal Server Error","message","Unexpected server error","path",r.getRequestURI()));}
}
