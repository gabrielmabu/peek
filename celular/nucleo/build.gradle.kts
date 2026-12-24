plugins {
    kotlin("jvm")
}

kotlin {
    jvmToolchain(21)
    compilerOptions.jvmTarget = org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17
}

java {
    sourceCompatibility = JavaVersion.VERSION_17
    targetCompatibility = JavaVersion.VERSION_17
}

dependencies {
    api("org.jetbrains.kotlinx:kotlinx-serialization-json:1.9.0")
    testImplementation(kotlin("test"))
    testImplementation("org.conscrypt:conscrypt-openjdk-uber:2.5.2") // o TLS do Android, para o celular de mentira do pareamento
}

tasks.test {
    useJUnitPlatform()
    maxParallelForks = 4
    systemProperty("junit.jupiter.execution.timeout.default", "30 s") // um teste preso falha, em vez de prender todos
    testLogging { events("failed"); exceptionFormat = org.gradle.api.tasks.testing.logging.TestExceptionFormat.FULL }
}
