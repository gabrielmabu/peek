plugins {
    id("com.android.application")
    kotlin("android")
}

// Aplicativos de mentira, para testar o Piko sem banco nem conversa de verdade.
android {
    namespace = "ficticio"
    compileSdk = 36
    buildToolsVersion = "36.0.0"
    defaultConfig {
        minSdk = 30
        targetSdk = 36
        versionCode = 1
        versionName = "1"
    }
    flavorDimensions += "qual"
    productFlavors {
        create("banco") { applicationId = "br.ficticio.banco" }
        create("mensageiro") { applicationId = "br.ficticio.mensageiro" }
        create("claude") { applicationId = "com.anthropic.claude" } // só o nome é o dele, para testar a volta do banco
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
}

kotlin {
    jvmToolchain(21)
    compilerOptions.jvmTarget = org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17
}
