package com.intelliwatt;
import org.springframework.beans.factory.annotation.Value;import org.springframework.context.annotation.*;import org.springframework.web.servlet.config.annotation.*;
@Configuration public class WebConfig { @Value("${intelliwatt.frontend-origin:http://localhost:5173}") String origin; @Bean WebMvcConfigurer cors(){return new WebMvcConfigurer(){@Override public void addCorsMappings(CorsRegistry r){r.addMapping("/api/**").allowedOrigins(origin).allowedMethods("GET","POST","PUT","OPTIONS").allowedHeaders("*");}};} }
