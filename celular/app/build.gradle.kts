plugins {
    id("com.android.application")
    kotlin("android")
}

val loja: String? = System.getenv("PIKO_CHAVEIRO") // o arquivo com a chave de assinatura, que nunca vai para o repositório

android {
    namespace = "piko.celular"
    compileSdk = 36
    buildToolsVersion = "36.0.0"
    defaultConfig {
        applicationId = "io.github.gabrielmabu.piko"
        minSdk = 30
        targetSdk = 36
        // O teste da atualização precisa de uma versão mais nova do que esta.
        versionCode = (findProperty("versaoDeTeste") as String?)?.toInt() ?: 12
        versionName = if (hasProperty("versaoDeTeste")) "99.0.0" else "0.6.2"
        ndk.abiFilters += setOf("arm64-v8a", "armeabi-v7a", "x86_64")
    }
    buildFeatures.buildConfig = true
    signingConfigs {
        if (loja != null) {
            create("piko") {
                storeFile = file(loja)
                storePassword = System.getenv("PIKO_CHAVEIRO_SENHA")
                keyAlias = "piko"
                keyPassword = System.getenv("PIKO_CHAVEIRO_SENHA")
            }
        }
    }
    buildTypes {
        release {
            // O que foi testado é o que se instala: sem encurtar nem embaralhar o código.
            isMinifyEnabled = false
            signingConfig = signingConfigs.getByName(if (loja != null) "piko" else "debug")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    lint {
        warningsAsErrors = false
        abortOnError = true
        // A tela de início é feita em código, e o aplicativo só existe em português.
        disable += setOf("SetTextI18n", "HardcodedText", "GradleDependency", "AndroidGradlePluginVersion", "NewerVersionAvailable")
    }
    packaging.resources.excludes += "META-INF/**"
}

kotlin {
    jvmToolchain(21)
    compilerOptions.jvmTarget = org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17
}

dependencies {
    implementation(project(":nucleo"))
    implementation("org.conscrypt:conscrypt-android:2.5.3") // o TLS que pareia com a depuração por Wi-Fi
}
