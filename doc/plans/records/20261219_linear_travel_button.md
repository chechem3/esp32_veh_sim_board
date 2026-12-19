---
title: PCB 上线性有行程按钮的实现方案
summary: 梳理在 PCB 上做出带行程、能连续读出开度的按钮的各种方案
status: Done          # Idea / Draft / Locked / Done
class:                # S / M / L（成稿时填）
type: research        # research（研究类，走 gsw-research）或留空（实现类）
language: zh
packages: []
requirements: []
tracker: pending
mr:                   # gsw-ship 开完 MR/PR 后填链接
---

## Why

来自本次 ZCode 会话（gsw-research）的用户请求

> 调研一下，如果在 PCB 板上实现一个有行程的按钮（即线性的有行程按钮），有什么方案？

触发背景：[ESP32 车辆动力学模拟与仪表盘玩具硬件方案](20261219_esp32_dash_pcb.md) 需要两枚能读出连续开度的线性油门、线性制动键。草案暂用磁轴配模拟霍尔传感器，评审表里同时提到可换成带导轨和回簧的长行程压杆，需要一份方案盘点作为取舍依据。

## Ideas and options

## Decision

## Detailed design

## Acceptance checks

## Steps

## Result

2026-12-19 完成[调研报告](../../research/202612192208_线性有行程按钮方案调研.md)，盘点 11 种方案，附[六种测量原理示意图](../../research/202612192208_线性有行程按钮方案调研/原理示意图.png)。未做选型，取舍留给 gsw-plan。
