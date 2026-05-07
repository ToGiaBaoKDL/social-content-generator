# Social Content Generator Architecture

This document describes the underlying architecture and data flow of the Social Content Generator pipeline. The tool operates using a modular 5-step process orchestrated by a central pipeline runner.

## 1. System Architecture Diagram

This flowchart illustrates the relationships between user inputs, the core platform modules, pipeline execution steps, and the resulting multimedia artifacts.

```mermaid
graph TD
    classDef default fill:#f8f9fa,stroke:#ced4da,stroke-width:2px;
    classDef step fill:#e7f5ff,stroke:#339af0,stroke-width:2px;
    classDef io fill:#f3f0ff,stroke:#845ef7,stroke-width:2px;

    %% Entry
    CLI["User CLI (Platforms)"]:::io --> Pipeline["Core Pipeline"]:::default

    %% Pipeline Steps
    subgraph execute ["5-Step Pipeline execution"]
        direction TB
        S1["1. Scrape Post Data"]:::step
        S2["2. Capture Screenshots"]:::step
        S3["3. Build Manifest Map"]:::step
        S4["4. Generate TTS Audio"]:::step
        S5["5. Assemble Video"]:::step
        
        Pipeline --> S1 --> S2 --> S3 --> S4 --> S5
    end

    %% Dependencies and Outputs
    Tools["External Tools<br>(Playwright, TTS, FFmpeg)"]:::default
    Artifacts["Output folder<br>(artifacts/)"]:::io

    S2 & S4 & S5 -.-> Tools
    S1 & S2 & S3 & S4 & S5 -.-> Artifacts
```

---

## 2. Pipeline Sequence Diagram

This sequence diagram details the sequential nature of the pipeline, illustrating the lifecycle of a post from the moment a user initiates a scrape command to the final generated `.mp4` video.

```mermaid
sequenceDiagram
    participant CLI as CLI (__main__)
    participant Pipe as Pipeline Runner
    participant Deps as External Tools
    participant Out as Local Storage (artifacts/)
    
    CLI->>Pipe: run_pipeline(Config)
    
    note over Pipe: 1. Scrape Data
    Pipe->>Out: Save raw data.json
    
    note over Pipe: 2. Capture Screenshots
    Pipe->>Deps: Playwright browser capture
    Deps-->>Pipe: screenshots (.png)
    Pipe->>Out: Save images & manifest.json
    
    note over Pipe: 3. Audio Synthesis
    Pipe->>Deps: Generate TTS voiceovers
    Deps-->>Pipe: audio (.wav)
    Pipe->>Out: Save audio files
    
    note over Pipe: 4. Composition
    Pipe->>Deps: FFmpeg video assembly
    Deps-->>Pipe: final video (.mp4)
    Pipe->>Out: Save final_video.mp4
    
    Pipe-->>CLI: Success
```

## Summary

This modular design decouples the platform-specific scraping and locating of elements from the core generation pipeline. New platforms only need to implement a scraper and a specialized screenshot script to seamlessly integrate into the video creation engine.
